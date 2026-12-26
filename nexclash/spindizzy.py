"""Spindizzy (Electric Dreams, 1986, 48K) - engine 'spindizzy': the craft, the moving enemies and the jewels as hardware
sprites. Facts and design: games/spindizzy.md; hooks: asm/spindizzy_hooks.asm; the game's places: docs/sites/spindizzy.json (no
game address stands in this module).

The game cuts a moving thing into pieces, one for each 16 x 8 cell it touches, and its compositor merges tiles and pieces in depth
order. The build lets that compositor cut the sprites: a piece goes from ready pictures (made here from the game's own data) into
the figure's canvas, and every layer that comes after it in the cell takes out what it covers. The scenery on the screen is then
whole, and each sprite shows exactly what the original shows of the figure. The compositor runs at 28 MHz and waits for the
original's own time (counted by cells, layers and pieces).
"""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck

ENGINE = 'spindizzy'
T = sitetable.load(ENGINE)
S = T.site
CMP = list(hooklib.CMP_R)               # R included: the game reads it (border colours)

COMP, BODY_, READY, READY2 = S('local.compose.entry'), S('local.compose.body'), S('local.compose.copy'), S('local.compose.copy2')
CLEAR, ROOM, ROOM_ROW, ROW_END = S('screen.clear'), S('local.room.redraw'), S('local.room.row'), S('local.room.rowend')
CHAR, PASS, PIECE = S('local.print.char'), S('main.loop'), S('plotter.entry')
FORMS, JEWEL = S('gfx.table'), S('local.gfx.jewel')
RAM = hwaddr.BANK_SIZE
STUBS = 0xB180                          # not-address: the hooks' entries in free RAM (asm ORG)
STUBS_END = 0xB200                      # not-address: the end of the zero bytes there
CODE = 0x0800                           # not-address: the state page's code (asm ORG)
STATE, PICPG, PICBANK = 21, 24, 12      # not-address: 8K pages (asm): the state page, the ready pictures; their 16K bank
WIN = 0x2000                            # not-address: slot 1
PTAB, ENT, EXPAND, CANVAS = 0x180, 0x200, 0x400, 0x1700     # not-address: state page offsets (asm)
NENT, ESIZE, ROWS, CROW = 8, 16, 18, 16                    # not-address: asm: figures, bytes an entry, canvas lines, bytes a line
CSIZE = ROWS * CROW
CODE_END = 0x1500                       # not-address: the clean cells lie from here to the canvases (asm)
E_SHOWN, E_KIND, E_Y, E_COL, E_PIC, E_OLDY, E_SET, E_CAN, E_OFF, E_SLOT = 1, 2, 3, 4, 5, 7, 8, 9, 13, 14     # asm
FORM_SIZE, NFORM = 0x400, 3             # not-address: bytes a form (8 places, picture and mask pages in turn); forms
MASK = 0x100                            # not-address: a mask lies 256 bytes above its picture
V_NCOPY = 0x113                         # not-address: state page: cells copied by the last call (asm)
NPIC = 28                               # pictures: 3 forms x 8 places, 4 jewels

# One fixed colour a figure type (owner default), ink + 8 x bright: craft dark white, enemies red, jewels magenta
KINDS = ('craft', 'enemy', 'jewel')
COLOUR = {'craft': 7, 'enemy': 2, 'jewel': 3}

COLOURS = 'docs/profiles/spindizzy_colours.json'
BODY_ENTRY, INSIDE_ENTRY, OUTLINE_ENTRY = 1, 2, 3       # the parts of a canvas's dots
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='the hooks cut ready 18-line canvases into patterns as the game runs', kinds=('form', 'jewel'),
                          body=BODY_ENTRY, inside=INSIDE_ENTRY, outline=OUTLINE_ENTRY),
            'note': 'Spindizzy: graphic byte -> 8 pattern values (0 = the default); values 1-15 as on the sheet'}
PAINT_COLS = (2, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15)      # the colours (ink + 8 x bright) of values 4-15 (asm paints)
NEXT8 = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)   # asm colours
BODY, BLACK, RING = BODY_ENTRY, INSIDE_ENTRY, OUTLINE_ENTRY

scenery_map = scenerypaint.ula_map      # the room's cells as shown; its source is the cell map map.cells


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 64K view the sites table reads (the converter's snapshot has no machine field)."""
    machine = '48K'

    def __init__(self, ram):
        self.memory = bytes(RAM) + bytes(ram)


def is_spindizzy(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        return not snap.is128 and not T.check(_View(snap.banks[5] + snap.banks[2] + snap.banks[0]))
    return T.accepts(snap)


# ---- the pictures -----------------------------------------------------------------------------------------------------

def picture_at(n):
    """Address of picture n (4 bytes a line, 16 lines; 8 places of the craft, a pixel apart) in the snapshot's memory."""
    if n >= 8 * NFORM:
        return JEWEL + 64 * (n - 8 * NFORM)                         # not-address: 64 bytes a picture
    return FORMS + FORM_SIZE * (n >> 3) + 0x200 * (n >> 2 & 1) + 64 * (n & 3)     # not-address: 4 places a page


def shape(peek, n):
    """(ink pixels, blanked pixels) of picture n: {(x, y)}, 32 x 16."""
    a = picture_at(n)
    bit = lambda base, x, y: peek(base + 4 * y + (x >> 3)) >> (7 - (x & 7)) & 1
    pts = [(x, y) for y in range(16) for x in range(32)]
    return {p for p in pts if bit(a, *p)}, {p for p in pts if not bit(a + MASK, *p) and not bit(a, *p)}


def enclosed(ink):
    """Pixels the ink encloses (joined up, down, left, right to no pixel outside)."""
    todo, out = [(-1, -1)], {(-1, -1)}
    while todo:
        x, y = todo.pop()
        for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if -1 <= q[0] <= 32 and -1 <= q[1] <= 16 and q not in out and q not in ink:
                out.add(q)
                todo.append(q)
    return {(x, y) for x in range(32) for y in range(16)} - out - ink


def values(peek, n, cmap=(), ring=True):
    """{(x, y): pattern value} of picture n: its ink, black where the game blanks a pixel the ink encloses, and the outline: one
    pixel, up, down, left and right of the figure."""
    ink, cut = shape(peek, n)
    solid = {p: BODY for p in ink}
    solid.update({p: BLACK for p in enclosed(ink) & cut})
    out = dict(solid)
    if ring:
        for x, y in solid:
            for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                out.setdefault(q, RING)
    a = picture_at(n)
    for (x, y) in list(out):
        if 0 <= x < 32 and 0 <= y < 16:
            e = cmap.get('%04X' % (a + 4 * y + (x >> 3))) if cmap else None
            if e and e[2][x & 7]:
                out[x, y] = e[2][x & 7]
    return out


def ready(peek, n, cmap=(), ring=True):
    """Picture n as a canvas: 18 lines of 32 pixels, 4 bits each; the picture's first pixel is the canvas's (2, 1)."""
    out = bytearray(CSIZE)
    for (x, y), c in values(peek, n, cmap, ring).items():
        x += 2
        if not (0 <= x < 32 and 0 <= y + 1 < ROWS):
            raise ValueError('picture %d leaves its canvas at %d, %d' % (n, x, y))
        out[(y + 1) * CROW + (x >> 1)] |= c << (0 if x & 1 else 4)
    return bytes(out)


def pictures(peek, cmap=(), ring=True):
    return b''.join(ready(peek, n, cmap, ring) for n in range(NPIC))


def state_page(code):
    """The state page: tables, entries, code (the canvases are empty)."""
    page = bytearray(CANVAS)
    for n in range(NPIC):
        page[PTAB + 2 * n:PTAB + 2 * n + 2] = (WIN + CSIZE * n).to_bytes(2, 'little')
    for e in range(NENT):
        a = ENT + ESIZE * e
        page[a + E_CAN:a + E_CAN + 2] = (CANVAS + CSIZE * e).to_bytes(2, 'little')
        page[a + E_SLOT] = 4 * e
    for c in range(256):
        for k in range(4):
            page[EXPAND + 256 * k + c] = (0 if c >> (7 - 2 * k) & 1 else 0xF0) | (0 if c >> (6 - 2 * k) & 1 else 0x0F)
    if CODE + len(code) > CODE_END:
        raise ValueError('the hooks reach the clean cells')
    page[CODE:CODE + len(code)] = code
    return bytes(page)


def _quarters(pics):
    """The canvases as 16 x 16 patterns, four a picture (left, right, then below: empty under the canvas's last line)."""
    out = bytearray()
    for n in range(NPIC):
        c = pics[n * CSIZE:(n + 1) * CSIZE].ljust(32 * CROW, b'\0')
        for top, left in ((0, 0), (0, 8), (16, 0), (16, 8)):
            out += b''.join(c[CROW * y + left:CROW * y + left + 8] for y in range(top, top + 16))
    return bytes(out)


def _canvases(pats):
    """_quarters undone."""
    out = bytearray()
    for n in range(NPIC):
        for y in range(ROWS):
            at = 512 * n + 256 * (y >> 4) + 8 * (y & 15)        # not-address: 512 bytes a picture's four patterns
            out += pats[at:at + 8] + pats[at + 128:at + 136]    # not-address: the pattern to the right
    return bytes(out)


def dress_figures(nex, rules):
    """A paint file's figure rules on the ready pictures (figpaint): forms 0-23 (the craft and, in other forms, the enemies), jewels."""
    from . import figpaint, recolour as rc
    pics = rc.banks(nex)[PICBANK][:NPIC * CSIZE]
    figs = {'%s:%d' % ('jewel' if n >= 8 * NFORM else 'form', n): (2, list(range(4 * n, 4 * n + 4))) for n in range(NPIC)}
    pats = figpaint.apply(_quarters(pics), figs, RECOLOUR['roles'], rules)
    return rc.splice(nex, {PICBANK: _canvases(pats).ljust(RAM, b'\0')})[0]


# ---- painting -----------------------------------------------------------------------------------------------------------

def load_colours():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    return coloursheet.load(p if os.path.isabs(p) else os.path.join(rc.HERE, p))


def paint_bytes():
    """Every graphic byte a paint key may name."""
    return {picture_at(n) + k for n in range(NPIC) for k in range(64)}


def check_colours(peek, cmap):
    known = paint_bytes()
    for key, e in cmap.items():
        a = int(key, 16)
        if a not in known:
            raise ValueError('paint entry %s is no figure graphic' % key)
        if peek(a) != e[0]:
            raise ValueError('paint entry %s was made for byte %02X, the game has %02X' % (key, e[0], peek(a)))


def colour_identity(peek):
    """What a colour map's keys mean for this game (docs/COLOURS.md, Identity)."""
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'graphic-byte-1',
            'inputs': hashlib.md5(bytes(peek(a) for a in sorted(paint_bytes()))).hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """A sprite build painted with cmap -> (bytes, info). Only the bank of ready pictures changes; the game never maps it."""
    from . import recolour as rc
    peek, banks, p = rc.nex_peek(nex), rc.banks(nex), Patch(cmap={})
    for a, _, new in p.sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError('not a Spindizzy sprite build: site %04X' % a)
    plain, bare = pictures(peek), pictures(peek, ring=False)
    old = bytes(banks.get(PICBANK, b''))[:len(plain)]
    if not old:
        raise ValueError('not a Spindizzy sprite build of this version')
    check_colours(peek, cmap)
    out, changed = rc.splice(nex, {PICBANK: pictures(peek, cmap, old != bare).ljust(RAM, b'\0')})
    return out, {'banks changed': changed, 'graphic bytes painted': len(cmap)}


def sheets(peek, stem, colours=None):
    """The painting sheet, one figure a picture in the colours the build draws: STEM_PAINTING_SPRITES.png and its layout."""
    from . import coloursheet
    rgb = coloursheet.palette_rgb([0, NEXT8[COLOUR['craft']], 0, 0] + [NEXT8[c] for c in PAINT_COLS])
    comps = []
    for n in range(NPIC):
        a, craft = picture_at(n), n < 8 * NFORM
        d = 4 + PAINT_COLS.index(COLOUR['craft'] if craft else 7)       # not-address: the jewels on the sheet: white
        cells = [(8 * c, y, a + 4 * y + c) for y in range(16) for c in range(4)]
        px = [(x + b, y, '%04X' % q, b, on, d * on) for x, y, q in cells for b in range(8) for on in (peek(q) >> (7 - b) & 1,)]
        comps.append({'group': 'form %d' % (n >> 3) if craft else 'jewel', 'count': 1, 'parts': [
            {'id': 'picture-%04X' % a, 'size': 8, 'w': 32, 'h': 16, 'dx': 0, 'dy': 0, 'dmir': 0, 'pixels': px,
             'entries': {'%04X' % q: [peek(q), 0] for _, _, q in cells}}]})
    return coloursheet.write(comps, stem + '_PAINTING_SPRITES.png', stem + '_PAINTING_SPRITES_layout.json', rgb,
                             colours=colours, unique=True, paint_clear=True, identity=colour_identity(peek))


# ---- the patch ----------------------------------------------------------------------------------------------------------

def enter(snap):
    """The snapshot waits in the ROM's PAUSE, with the rest of a BASIC line (RANDOMIZE USR) still to run. PAUSE and its keyboard scan
    are the same in NextZXOS's ROM, the way back into BASIC is not: there it ends in a reset (seen in JNext, the plain conversion of the
    snapshot too). So PAUSE returns to a few bytes of ours, which leave what BASIC leaves at the USR (its variables, stack, HL', SP, BC
    and R, read from the original run to that point) and go on to the game's entry; the wait for a key stays."""
    k, at = snap.sp - RAM, FRONT - RAM
    ram = bytearray(snap.banks[5])
    if bytes(ram[k:k + 2]) != STMT_RET or any(ram[at:at + len(front())]):
        raise ValueError('the snapshot does not wait in PAUSE')
    ram[k:k + 2] = FRONT.to_bytes(2, 'little')
    ram[at:at + len(front())] = front()
    snap.banks[5] = bytes(ram)


BREAK_KEY = 0x1F54                      # not-address: the ROM's test for BREAK, the same in NextZXOS's ROM: BASIC makes it once on its way
STMT_RET = b'\x76\x1B'                  # not-address: 0x1B76, the ROM's return into the BASIC line
FRONT = 0x5E00                          # not-address: zero bytes below the game that nothing touches
BASIC = ((0x5C47, 4), (0x5C5D, 0x2C), (0x5C67, 0x2D), (0x5C74, 0xB6), (0x5D31, 0xB2))    # not-address: SUBPPC, CH_ADD, X_PTR, T_ADDR, the number's bytes
USR_STACK = 0x60E0, bytes.fromhex('b72d2e5d295d00b22b2d65330000ed100d000900851c101c521b761b')     # not-address: the stack at the USR call, from 8 bytes below SP
USR_SP, USR_HL2, USR_R, USR_HL, USR_DE = 0x60E8, 0x2758, 70, 0x2D2B, 0x5D2E      # not-address: SP and HL' at the USR call; the opcode fetches BASIC takes, less these bytes'


def front():
    w = lambda v: v.to_bytes(2, 'little')
    to, stack = USR_STACK
    code = b'\xF3\xCD' + w(BREAK_KEY) + b''.join(b'\x3E' + bytes((v,)) + b'\x32' + w(a) for a, v in BASIC)                      # DI, the variables
    code += b'\x21' + w(FRONT + len(code) + 45) + b'\x11' + w(to) + b'\x01' + w(len(stack)) + b'\xED\xB0'      # the stack
    code += b'\x31' + w(USR_SP) + b'\xD9\x21' + w(USR_HL2) + b'\xD9\x01' + w(S('start.entry'))                # SP, HL', BC
    code += b'\xED\x5F\x6F\xC6' + bytes((USR_R & 0x7F,)) + b'\xAD\xE6\x7F\xAD\xED\x4F'                       # R, bit 7 kept
    code += b'\x21' + w(USR_HL) + b'\x11' + w(USR_DE) + b'\x3E\x00\xFB\xC3' + w(S('start.entry'))              # HL, DE, A, EI, the game
    return code + stack


class Plain:
    """The game as it is; the ROM's PAUSE returns to the game's own entry."""
    name = 'Spindizzy, plain: PAUSE goes on to the USR address of its BASIC line'
    ring, sites, stub_extra, setup_call, hook_page_data, extra_banks, uses_printer_buffer = None, [], b'', None, b'', {}, False

    def apply(self, snap):
        if not is_spindizzy(snap):
            raise ValueError('not the Spindizzy dump')
        enter(snap)


class Patch:
    name = 'Spindizzy: craft, enemies, jewels -> hardware sprites (entries in free RAM, state page at slot 0, pictures at slot 1)'

    def __init__(self, ring=True, cmap=None, skip=(), page_code=None, ram_code=None):
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.ram_code = ram_code or bytes.fromhex(h['ram'])
        self.page_code = bytearray(page_code or bytes.fromhex(h['page']))
        k = self.syms['kinds'] - CODE
        self.page_code[k:k + len(KINDS)] = bytes(COLOUR[n] << 4 for n in KINDS)
        self.ring, self.cmap, self.skip = ring, cmap, skip
        self.stub_extra, self.setup_call = bytes.fromhex(h['setup']), self.syms['setup']
        self.uses_printer_buffer = False
        self.hook_page_data, self.extra_banks = state_page(bytes(self.page_code)), {}
        s, w = self.syms, lambda v: v.to_bytes(2, 'little')
        site = lambda name, op, sym: (S(name), T.expected(name)[:3], op + w(s[sym]))
        JP, CALL = b'\xC3', b'\xCD'
        self.sites = [site('local.compose.entry', JP, 's_comp'), site('local.compose.copy', CALL, 'h_ready'),
                      site('local.cell.start', CALL, 'h_cell'), site('local.copy.call', CALL, 'h_copy'), site('local.cell.tile', CALL, 'h_tile'),
                      site('local.cell.piece1', CALL, 'h_piece'), site('local.cell.piece2', CALL, 'h_piece'),
                      site('screen.clear', CALL, 's_hide'), site('local.room.rowend', JP, 's_row'),
                      site('local.print.char', JP, 's_char')]
        self.sites = [v for v in self.sites if v[0] not in skip]
        self.own = [(a, bytes(new)) for a, _, new in self.sites] + [(STUBS, self.ram_code)]

    def apply(self, snap):
        if snap.is128:
            raise ValueError('the Spindizzy patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Spindizzy dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        orig = bytes(RAM) + bytes(ram)
        peek = orig.__getitem__
        if any(orig[STUBS:STUBS_END]) or STUBS + len(self.ram_code) > STUBS_END:
            raise ValueError('the entries\' place is not free')
        if [peek(FORMS + FORM_SIZE * k + 1) for k in range(NFORM)] != [0xC0, 0x80, 0]:   # not-address: the bytes the hook tells the forms by
            raise ValueError('the three forms are not in their first order')
        self.orig = orig
        cmap = load_colours() if self.cmap is None else self.cmap
        check_colours(peek, cmap)
        for a, old, new in self.sites + [(STUBS, bytes(len(self.ram_code)), self.ram_code)]:
            if orig[a:a + len(old)] != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * RAM:(k + 1) * RAM]) for k in range(3))
        self.extra_banks = {PICBANK: pictures(peek, cmap, self.ring).ljust(RAM, b'\0')}
        enter(snap)


def build(z80, out, name, say, patch=None):
    """One .nex and its two boot checks -> (path, clean?)."""
    from . import z80tonex as zt
    from .nextboot import check
    path, patch = os.path.join(out, name + '.nex'), patch or Plain()
    conv = zt.convert(z80, path, None, True, quiet=True, patch=patch)
    tail = (conv[1], conv[1] + len(conv[2]))
    unused = (hwaddr.PRINTER_BUFFER, hwaddr.PRINTER_BUFFER + 256)      # NEXLOAD fills it
    bad = check(path, z80, patch, tail) + check(path, z80, patch, unused, nexload=True)
    say('%-10s: %s  %s  boot %s' % ('Plain' if patch.ring is None else 'Sprites' if patch.ring else 'Toggle', os.path.basename(path),
                                     hashlib.md5(open(path, 'rb').read()).hexdigest(), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return path, not bad


# ---- the patched machine --------------------------------------------------------------------------------------------------

RT, RPC, RSP = 25, 24, 12               # not-address: SkoolKit register indexes: T, PC, SP
RIM = 27                                # not-address: SkoolKit's interrupt mode register
SCREEN_ALL = (hwaddr.SCREEN, hwaddr.ATTR + hwaddr.ATTR_SIZE)      # what the build's machine keeps as its own
STACK = 64                              # not-address: bytes below SP a hook may leave different
FULL = (1 << 256) - 1
LINES = 312                             # not-address: lines a frame


class _Nm(hooklib.NextModel):
    """NextModel with slots 0 and 1 (the state page, the pictures); every sprite write is checked against the beam."""

    def __init__(self, sim, patch):
        from .build import rom48
        self.sinclair, self.slot = bytes(rom48()), [0xFF, 0xFF]
        self.pages = {STATE: bytearray(patch.hook_page_data.ljust(0x2000, b'\0'))}      # not-address: an 8K page
        for b, d in patch.extra_banks.items():
            for k in (0, 1):
                self.pages[2 * b + k] = bytearray(d[0x2000 * k:0x2000 * (k + 1)])       # not-address: 8K pages
        self.pal, self.clip, self.ci, self.torn = {}, [0, 255, 0, 191], 0, []
        hooklib.NextModel.__init__(self, sim)

    def nextreg(self, reg, v):
        k = reg - hwaddr.NR_MMU0
        if k in (0, 1):
            m, lo = self.sim.memory, 0x2000 * k             # not-address: 8K slots
            if self.slot[k] in self.pages:
                self.pages[self.slot[k]][:] = m[lo:lo + 0x2000]
            m[lo:lo + 0x2000] = self.pages[v] if v in self.pages else self.sinclair[lo:lo + 0x2000]
            self.slot[k] = v
        elif reg == 0x41:
            i = self.nr.get(0x40, 0)
            self.pal[i] = v
            self.nr[0x40] = i + 1 & 255
        elif reg == 0x1C and v & 2:
            self.ci = 0
        elif reg == 0x19:
            self.clip[self.ci] = v
            self.ci = self.ci + 1 & 3
        hooklib.NextModel.nextreg(self, reg, v)

    def _attr(self, n, k, v):
        """A write that changes a sprite the beam is on, or puts one where the beam is, is a torn figure."""
        a = self.attrs[n]
        if a[k] != v and k < 4:
            L = self.line()
            on = [y for y, s in ((a[1], a[3]), (v if k == 1 else a[1], v if k == 3 else a[3])) if s & 0x80]
            at = (a[3] & 63) * 256 + (a[4] << 1 & 128)
            if any(y - 32 <= L < y - 16 and any(self.pattern[at + 8 * (L - y + 32):at + 8 * (L - y + 33)]) for y in on):
                self.torn.append((n, k, L, a[1] - 32))
        hooklib.NextModel._attr(self, n, k, v)

    def read_port(self, regs, port):
        if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
            return hooklib.NextModel.read_port(self, regs, port)
        return 0xFF


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _regs(sim, regs):
    for i, v in enumerate(regs):
        sim.registers[i] = v


class Rig:
    """The original and the patched game run over the same call from the same state; the build keeps its own screen and sprites."""

    def __init__(self, patch):
        from .sk import _rw_simulator
        self.patch, self.own = patch, patch.own
        self.o = _rw_simulator()(bytearray(0x10000), {})
        self.o.set_tracer(_NoPorts())
        self.sim = _rw_simulator()(bytearray(0x10000), {})
        self.nm = _Nm(self.sim, patch)
        self.o.int_active = self.sim.int_active = 0     # no interrupt is delivered here, so none may upset a hook's LD A,I
        m = self.sim.memory
        m[:RAM] = self.o.memory[:RAM] = self.nm.sinclair
        org = patch.setup_call
        m[org:org + len(patch.stub_extra)] = patch.stub_extra
        hooklib.call(self.sim, org, {RSP: 0xFFE0})      # not-address: a stack for the start-up
        self.screen = bytes(SCREEN_ALL[1] - SCREEN_ALL[0])
        self.before = None                              # the original's screen when the last call ended
        self.cost = collections.defaultdict(list)
        self.loose = {}                                 # {line: row mask}: cells the game had no piece left for in the last call
        self.stray = {}                                 # {line: row mask}: ink the original left behind (see left_behind)
        self.low = self.speed = 0

    def load(self, mem, regs):
        """Both machines at the start of a call. What the game wrote on the screen outside the calls is put on the build's too."""
        lo, hi = SCREEN_ALL
        now = bytes(mem[lo:hi])
        if self.before is None:
            self.screen = now
        elif now != self.before:
            s = bytearray(self.screen)
            for i, (a, b) in enumerate(zip(now, self.before)):
                if a != b:
                    s[i] = a
            self.screen = bytes(s)
        self.o.memory[RAM:] = mem[RAM:]
        m = self.sim.memory
        m[RAM:] = mem[RAM:]
        m[lo:hi] = self.screen
        for a, d in self.own:
            m[a:a + len(d)] = d
        _regs(self.o, regs)
        self.nm.real, self.nm.t_last = regs[RT] + 248 * self.nm.t_line, regs[RT]       # not-address: the frame's interrupt comes at line 248
        _regs(self.sim, regs)

    def finish(self):
        lo, hi = SCREEN_ALL
        self.before, self.screen = bytes(self.o.memory[lo:hi]), bytes(self.sim.memory[lo:hi])

    @staticmethod
    def _run(sim, sp, stop=None, limit=4000000):
        R, ops, m, n, least = sim.registers, sim.opcodes, sim.memory, 0, sp
        while R[RSP] != sp and (R[RPC] != stop or not n):
            ops[m[R[RPC]]]()
            if R[RSP] < least:
                least = R[RSP]
            n += 1
            if n > limit:
                return None
        return least

    def both(self, mem, regs, speed=0, stop=None):
        """The call at regs' PC in both machines, to its RET (or to the address stop). -> [failure]"""
        self.load(mem, regs)
        if speed != self.speed:                         # time owed at one CPU speed says nothing at another
            page, a = self.nm.pages[STATE], 0x120           # not-address: state page: HLIB_V_PACE (asm), CREDIT
            page[a:a + 26] = bytes(26)
            page[0x108:0x10A] = bytes(2)                    # not-address: CREDIT in the state page (asm)
            self.speed = speed
        nm, sp = self.nm, regs[RSP] + (8 if regs[RPC] == CHAR else 2)      # not-address: the printer has three registers on the stack
        nm.nr[7] = speed
        t0 = nm.now()
        a, b = self._run(self.o, sp, stop), self._run(self.sim, sp, stop)
        if a is None or b is None:
            return ['the call never returned (%s)' % ('original' if a is None else 'build')]
        if not speed:
            back = mem[regs[RSP]] | mem[regs[RSP] + 1] << 8
            where = 'play' if regs[RPC] == COMP and back == PASS else 'title and help' if regs[RPC] == COMP else ''
            self.cost[regs[RPC], where].append((nm.now() - t0, self.o.registers[RT] - regs[RT]))
        self.low = max(self.low, a - b)
        out, O, P = [], self.o.registers, self.sim.registers
        diff = [i for i in CMP if O[i] != P[i]]
        if diff:
            out.append('registers differ after %04X: %s' % (regs[RPC], [(i, O[i], P[i]) for i in diff]))
        om, pm = bytearray(self.o.memory[RAM:]), bytes(self.sim.memory[RAM:])
        for lo, hi in [SCREEN_ALL, (O[RSP] - STACK - (sp - b), O[RSP])] + [(x, x + len(d)) for x, d in self.own]:
            om[lo - RAM:hi - RAM] = pm[lo - RAM:hi - RAM]
        if om != pm:
            d = [i + RAM for i in range(len(pm)) if om[i] != pm[i]]
            out.append('memory differs after %04X: %d bytes, %s' % (regs[RPC], len(d), ['%04X' % x for x in d[:6]]))
        if nm.nr[7] != speed:
            out.append('speed not given back')
        if nm.slot != [0xFF, 0xFF]:
            out.append('a hook page left in')
        if nm.c['upload into a shown pattern!']:
            out.append('a pattern written while a sprite shows it')
            nm.c['upload into a shown pattern!'] = 0
        if regs[RPC] != COMP:
            nm.torn = [t for t in nm.torn if t[1] != 3]         # a screen cleared or painted over: the original wipes figures under the beam too
        if nm.torn:
            out.append('a sprite changed under the beam: %s' % nm.torn[:3])
            nm.torn = []
        self.finish()
        return out


# ---- pictures compared as 256-bit rows ------------------------------------------------------------------------------------

_ROWS = {}


def _pat_rows(p):
    """A 128-byte 4-bit pattern -> 16 x (figure colour, black body, outline) as 16-bit rows."""
    r = _ROWS.get(p)
    if r is None:
        r = []
        for y in range(16):
            v = [b >> s & 15 for b in p[8 * y:8 * y + 8] for s in (4, 0)]
            r.append(tuple(sum(1 << (15 - x) for x, q in enumerate(v) if f(q)) for f in
                           (lambda q: q == BODY or q > RING, lambda q: q == BLACK, lambda q: q == RING)))
        _ROWS[p] = r
    return r


def layer(nm):
    """The sprite layer in the clip window: 192 lines of [colour, black, outline], the top sprite's pixel."""
    out = [[0, 0, 0] for _ in range(192)]
    for a in nm.attrs:
        if not a[3] & 0x80:
            continue
        n = (a[3] & 63) * 2 + (a[4] >> 6 & 1)
        sh = 256 - 16 - ((a[0] | (a[2] & 1) << 8) - 32)
        for j, row in enumerate(_pat_rows(bytes(nm.pattern[128 * n:128 * n + 128]))):
            y = a[1] - 32 + j
            if nm.clip[2] <= y <= nm.clip[3] and 0 <= y < 192 and any(row):
                row = [(v << sh if sh >= 0 else v >> -sh) & FULL for v in row]
                occ = ~(row[0] | row[1] | row[2])
                out[y] = [q & occ | v for q, v in zip(out[y], row)]
    return out


def _line(m, y):
    a = (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2            # not-address: the screen's line order
    return int.from_bytes(m[a:a + 32], 'big')


_PLAIN = {}


def blanked(rig):
    """{line: row mask} of the pixels the game's own masks clear round the figures now shown: wider than the outline at corners."""
    out, nm = collections.defaultdict(int), rig.nm
    page = nm.pages[STATE]
    for e in range(NENT):
        a = page[ENT + ESIZE * e:ENT + ESIZE * (e + 1)]
        if a[E_SHOWN]:
            n = a[E_PIC]
            if n not in _PLAIN:
                peek = rig.first.__getitem__
                _PLAIN[n] = shape(peek, n)[1]
            for x, y in _PLAIN[n]:
                y, x = y + a[E_Y] - 31, x + 8 * (a[E_COL] - 4)
                if 0 <= x < 256:
                    out[y] |= 1 << 255 - x
    return out


def compare(rig, c):
    """The original's screen against the build's with its sprites -> {failure: pixels}. Under a figure colour the original's ink,
    under its black body the original's paper, elsewhere the same pixels; the outline may cover the original's ink, and scenery the
    game's wider mask clears beside a corner may show."""
    lay, bad, clr = layer(rig.nm), collections.Counter(), blanked(rig)
    o_, p_ = rig.before, rig.screen
    for y in range(192):
        o, p = _line(o_, y), _line(p_, y)
        col, blk, ring = lay[y]
        if y & 7 == 0:
            held, left = 0, 0
        occ = col | blk | ring
        loose = rig.loose.get(y, 0)
        if loose:
            c['pixels in cells the game had no piece left for'] += bin((o ^ p) & ~occ & loose | col & ~o & loose | blk & o & loose).count('1')
            o = o & ~loose | (p & ~occ | col) & loose
        if o == p and not occ:
            continue
        held |= o & col
        c['figure pixels compared'] += bin(col).count('1')
        c['pixels the outline covers'] += bin(o & ring).count('1')
        w = (o ^ p) & ~occ & FULL
        s = w & rig.stray.get(y, 0)
        if s:
            c['pixels the original leaves behind'] += bin(s).count('1')
            w &= ~s
        c['scenery pixels the game\'s mask clears'] += bin(w & clr[y] & p).count('1')
        for what, d in (('scenery pixels differ or a figure pixel no sprite covers', w & ~(clr[y] & p & ~o)),
                        ('sprite colour where the original has paper', col & ~o), ('black body where the original has ink', blk & o)):
            if d:
                bad[what] += bin(d).count('1')
                left |= d & p
        if y & 7 == 7:
            for x in range(32):
                c['cells the original gives a figure'] += held >> 8 * x & 255 != 0
                c['cells still holding a figure'] += left >> 8 * x & 255 != 0
    n = SCREEN_ALL[1] - SCREEN_ALL[0] - hwaddr.ATTR_SIZE
    if o_[n:] != p_[n:]:
        bad['colour cells differ'] += sum(a != b for a, b in zip(o_[n:], p_[n:]))
    return bad


def places(rig):
    """{entry: (kind, first line, first column of 8 pixels, columns)} of the figures shown now."""
    page, out = rig.nm.pages[STATE], {}
    for e in range(NENT):
        a = page[ENT + ESIZE * e:ENT + ESIZE * (e + 1)]
        if a[E_SHOWN]:
            out[e] = (a[E_KIND], a[E_OLDY] - 31, a[E_COL] - 4, 4 - a[E_OFF])
    return out


def left_behind(rig, was):
    """A figure the game did not draw in this call (its list of pieces was emptied: a jewel taken): the original's cells built anew lose
    their part of it, the others keep theirs until something is drawn there. The build takes such a figure off whole, and
    keeps one with no cell built anew. Notes what the original may still show; -> [entries gone with no cell of theirs built]."""
    now, m, bad = places(rig), rig.o.memory, []
    n = rig.nm.pages[STATE][V_NCOPY]
    cells = []
    for k in range(n):
        a = S('local.cell.list') + 2 * k
        a = m[a] | m[a + 1] << 8
        cells.append((a & 31, (a >> 11 & 3) * 64 + ((a & 0xE0) >> 2)))
    full, rig.loose = m[S('local.node.free')] == 0, {}
    for cx, cy in cells:                                 # a cell built anew shows nothing old any more
        for q in range(cy, cy + 8):
            if q in rig.stray:
                rig.stray[q] &= ~(0xFFFF << 8 * (30 - cx))
    if full:                                            # the list is full: its last pieces were dropped, the cells they were for not built
        for kind, y, x, w in now.values():
            for cx in {x & ~1, (x & ~1) + 2}:
                for cy in range(y & ~7, y + 16, 8):
                    if (cx, cy) not in cells and 0 <= cx < 32:
                        for q in range(max(cy, 0), min(cy + 8, 192)):
                            rig.loose[q] = rig.loose.get(q, 0) | 0xFFFF << 8 * (30 - cx)
                            rig.stray[q] = rig.stray.get(q, 0) | 0xFFFF << 8 * (30 - cx)     # and stays until it is built again
    if full or any(e not in now for e in was):
        for e, (kind, y, x, w) in was.items():
            if e in now and not full:
                continue
            if e not in now and not any(x - 2 < cx < x + w and y - 8 < cy < y + 16 for cx, cy in cells):
                bad.append((kind, y, x))
            for q in range(max(y, 0), min(y + 16, 192)):
                rig.stray[q] = rig.stray.get(q, 0) | ((1 << 8 * w) - 1) << 8 * (32 - x - w) & FULL if x + w <= 32 else FULL
    return bad


def shown(rig):
    """[(kind, picture)] of the figures shown now."""
    page = rig.nm.pages[STATE]
    at = [page[ENT + ESIZE * e:ENT + ESIZE * (e + 1)] for e in range(NENT)]
    return [(a[E_KIND], a[E_PIC]) for a in at if a[E_SHOWN]]


ROOM_DONE = S('local.room.done')
CALLS = {COMP: 'updates', CLEAR: 'screens cleared', ROOM: 'rooms painted', CHAR: 'characters'}


def verify(patch, rzx_path, stop=None, collect=0, progress=None, orig=None, first=0, fixed=False):
    """Replay the original; at each call of the compositor, the screen clearing, the room's painter and the character printer run the
    build's machine over the same call from the same state: registers (R too), memory, speed and pages at its end, no sprite or
    pattern written under the beam, and the two pictures (the build's own screen with its sprites, both carried on) pixel by pixel.
    -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    rig, st = Rig(patch), {'frame': 0, 'room': False, 'n': 0, 'last': 0}
    _PLAIN.clear()

    def fail(k, info=''):
        c[k + '!'] += 1
        if len(ex[k]) < 4:
            ex[k].append((st['frame'], info))

    def on_pc(pc, sim):
        if pc == ROOM_DONE:
            st['room'] = False
            return
        if st['room'] or st['frame'] < first:
            return
        mem, regs = bytes(sim.memory), list(sim.registers)
        st['n'] += 1
        rig.first = rig.first if hasattr(rig, 'first') else patch.orig
        c[CALLS[pc]] += 1
        if collect and len(states) < collect and pc == COMP and st['n'] % 97 == 5 and len(shown(rig)):
            states.append((mem, regs, rig.screen))
        if regs[RIM] != 2:
            c['calls outside interrupt mode 2, %s' % CALLS[pc]] += 1
        was = places(rig)
        for x in rig.both(mem, regs, 0 if fixed else (st['n'] >> 7) & 3):       # every 128 calls at another CPU speed: each hook gives it back
            fail(x.split(':')[0], x)
        st['room'] = pc == ROOM
        now = shown(rig)
        if pc == COMP:
            gone = left_behind(rig, was)
            if gone:
                fail('a figure gone that the original keeps', gone)
        else:
            if pc != CHAR:
                rig.stray, rig.loose = {}, {}
        if pc in (CLEAR, ROOM):
            c['figures taken off'] += len(was)
            if now or any(a[3] & 0x80 for a in rig.nm.attrs):
                fail('sprites left on', CALLS[pc])
        if pc == ROOM and rig.nm.clip != [0, 255, 0, 191]:
            fail('the sprite window left cut', rig.nm.clip)
        for k, v in compare(rig, c).items():
            fail(k + ' after ' + CALLS[pc], v)
        c['pictures compared'] += 1
        c['most figures'] = max(c['most figures'], len(now))
        if pc == COMP:
            for k, _ in now:
                c['%s shown' % KINDS[k]] += 1

    def frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 5000 == 0:
            progress(st['frame'], c)
    fc, err = RZ.trace(rzx_path, set(CALLS) | {ROOM_DONE}, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        fail('replay stopped: %s' % err)
    c['frames'] = fc
    if rig.low > STACK:
        fail('hook stack too deep', rig.low)
    c['deepest hook stack'] = rig.low
    for (a, where), v in rig.cost.items():
        b, o = sum(x for x, _ in v), sum(x for _, x in v)
        c['T a call, %s: original' % (where or CALLS[a])] = o // len(v)
        c['T a call, %s: build' % (where or CALLS[a])] = int(b / len(v))
        if a == COMP and len(v) > 100 and not (0.985 if where == 'play' else 0.96) < b / o < (1.015 if where == 'play' else 1.04):
            fail('the compositor does not take the original\'s time', (where, b / o))     # the title page's cells beside the room are only estimated
    c['pattern bytes'] = rig.nm.c['pattern bytes']
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit cases and broken builds ------------------------------------------------------------------------------------------

def _fresh(patch, state):
    """A machine at a collected moment of the compositor, the figures of that call drawn and shown: (Rig, memory, registers)."""
    rig = Rig(patch)
    rig.first = patch.orig
    mem, regs, screen = state
    rig.both(mem, regs)
    rig.screen = bytes(rig.before)                       # from here both screens: the scenery is taken from the build's own
    return rig, bytes(rig.o.memory), list(rig.o.registers)


def _call(rig, mem, regs, pc, c, name, speed=0, words=1, **kw):
    """One game routine in both machines, entered at pc with words words on the stack (the last the way back)."""
    regs = list(regs)
    regs[RPC], regs[RSP] = pc, regs[RSP] - 2 * words
    for k, v in kw.items():
        regs['AFBCDEHL'.index(k)] = v
    c['%s: cases' % name] += 1
    for x in rig.both(mem, regs, speed):
        c['%s: %s!' % (name, x.split(':')[0])] += 1


def hide_unit(patch, states):
    """The screen cleared and a room painted, entered with figures shown, at the four speeds."""
    def run(pc, st, speed):
        rig, mem, regs = _fresh(patch, st)
        c = collections.Counter()
        if not shown(rig):
            return ['no figure shown before'], []
        _call(rig, mem, regs, pc, c, 'hide', speed)
        if rig.nm.clip != [0, 255, 0, 191]:
            c['window left cut!'] += 1
        return [k for k in c if k.endswith('!')], [n for n, a in enumerate(rig.nm.attrs) if a[3] & 0x80]
    c = hooklib.hide_cases(states, {CLEAR: 'screen cleared', ROOM: 'room painted'}, run)
    c['cases'] = sum(v for k, v in c.items() if k.endswith((' ok', ' FAIL!')))
    return c


def row_unit(patch, states):
    """A room painted row by row: before each row, the figures' lines below it, and none above it, stay on show."""
    c = collections.Counter()
    for st in states[:3]:
        rig, mem, regs = _fresh(patch, st)
        want = [any(q) for q in layer(rig.nm)]
        nm, seen = rig.nm, []
        real = nm.nextreg

        def nextreg(reg, v):
            real(reg, v)
            if reg == 0x19 and nm.ci == 0:
                seen.append(([any(q) for q in layer(nm)], nm.clip[2]))
        nm.nextreg = nextreg
        from . import z80n
        z80n.install(rig.sim, nextreg)
        _call(rig, mem, regs, ROOM, c, 'rows')
        for k, (got, top) in enumerate(seen[:-1]):
            c['cases'] += 1
            if got != [w and y >= 8 * (k + 1) for y, w in enumerate(want)]:
                c['a row painted over figures still shown, or figures gone too early!'] += 1
        if len(seen) != 24:                              # not-address: rows of cells
            c['not every row cut the figures!'] += 1
    return c


def char_unit(patch, states):
    """Characters printed over and beside the figures: the original's screen against the build's with its sprites."""
    c = collections.Counter()
    for st in states[:3]:
        rig, clean = Rig(patch), _bare(patch, st)
        rig.first, rig.before, rig.screen = patch.orig, clean, clean
        mem, regs = bytearray(st[0]), st[1]
        mem[SCREEN_ALL[0]:SCREEN_ALL[1]] = clean
        rig.both(bytes(mem), regs)
        mem = bytes(rig.o.memory)
        for kind, y, x, w in list(places(rig).values()):
            for cy in range(max(y >> 3, 0), min((y + 15 >> 3) + 1, 22)):
                for cx in range(max(x - 1, 0), min(x + w + 1, 31)):
                    m = bytearray(mem)
                    a = hwaddr.SCREEN | (cy & 24) << 8 | (cy & 7) << 5 | cx
                    m[0x5C84:0x5C86] = a.to_bytes(2, 'little')          # not-address: DF_CC and S_POSN, what AT sets
                    m[0x5C88:0x5C8A] = bytes((33 - cx, 24 - cy))        # not-address: S_POSN, a system variable
                    m[0x5C51:0x5C53] = (0x5CBB).to_bytes(2, 'little')   # not-address: CURCHL: the main screen
                    m[0x5C3C] &= 0xFE                                   # not-address: TV_FLAG
                    m[0x5C3B] |= 1                                      # not-address: FLAGS, a system variable
                    q = list(regs)
                    q[RSP] -= 8
                    q[10], q[11] = 0x5C, 0x3A                           # not-address: IY as the ROM has it
                    q[RPC] = CHAR
                    q[0] = 65 + (cx + cy) % 26
                    m[SCREEN_ALL[0]:SCREEN_ALL[1]] = rig.before
                    c['cases'] += 1
                    for f in rig.both(m, q, (cx + cy) & 3):
                        c[f.split(':')[0] + '!'] += 1
                    for k in compare(rig, c):
                        c[k + '!'] += 1
                    mem = bytes(rig.o.memory)
    return c


def box_unit(patch, states):
    """The result box (never in the recording) opened over figures in play, up to its wait for a key: the picture, the figures cut."""
    c = collections.Counter()
    for k, st in enumerate(states):
        rig, clean = Rig(patch), _bare(patch, st)
        rig.first, rig.before, rig.screen = patch.orig, clean, clean
        mem, regs = bytearray(st[0]), list(st[1])
        mem[SCREEN_ALL[0]:SCREEN_ALL[1]] = clean
        rig.both(bytes(mem), regs)
        before = sum(bin(q[0]).count('1') for q in layer(rig.nm))
        mem, regs = bytes(rig.o.memory), list(rig.o.registers)
        regs[RPC], regs[RSP] = S('local.box'), regs[RSP] - 2
        c['cases'] += 1
        for f in rig.both(mem, regs, k & 3, S('local.wait.box')):
            c[f.split(':')[0] + '!'] += 1
        for f in compare(rig, c):
            c[f + '!'] += 1
        after = sum(bin(q[0]).count('1') for q in layer(rig.nm))
        c['boxes that cut a figure'] += 0 < after < before
        c['boxes that hide all'] += after == 0
        c['boxes beside the figures'] += after == before
    return c


def break_unit(patch, states):
    """The craft breaks into four copies that fly apart (once in the recording): all its pictures, one after another."""
    c = collections.Counter()
    for st in states[-2:]:
        rig, clean = Rig(patch), _bare(patch, st)
        rig.first, rig.before, rig.screen = patch.orig, clean, clean
        mem, regs = bytearray(st[0]), list(st[1])
        mem[SCREEN_ALL[0]:SCREEN_ALL[1]] = clean
        rig.both(bytes(mem), regs)
        mem, regs = bytes(rig.o.memory), list(rig.o.registers)
        regs[RSP] -= 2
        regs[RPC], regs[6], regs[7], regs[4], regs[5] = S('local.breakup'), 7, 0x35, 13, 0x60      # not-address: a place in the room
        back = regs[RSP] + 2
        while regs[RSP] != back and c['cases'] < 60:
            was = places(rig)
            c['cases'] += 1
            for f in rig.both(mem, regs, 0, S('local.step.drawn')):
                c[f.split(':')[0] + '!'] += 1
            left_behind(rig, was)
            for f in compare(rig, c):
                c[f + '!'] += 1
            c['most copies'] = max(c['most copies'], len(shown(rig)))
            mem, regs = bytes(rig.o.memory), list(rig.o.registers)
    return c


def _bare(patch, st):
    """The screen of the state's room without its figures: the build's own screen after the room is painted and the call repeated."""
    rig, mem, regs = _fresh(patch, st)
    c = collections.Counter()
    _call(rig, mem, regs, ROOM, c, 'bare')
    m = bytearray(st[0])
    m[SCREEN_ALL[0]:SCREEN_ALL[1]] = rig.screen
    rig.before = None
    rig.both(m, st[1])
    return rig.screen


def crowd_unit(patch, states, n=12, seed=5):
    """The game's own piece makers called with chosen places: four copies of the craft in every form (it breaks up), enemies and
    jewels over each other at random depths, up to the list's 30 pieces; then the compositor, and the pictures compared."""
    import random
    c, rnd = collections.Counter(), random.Random(seed)
    for st in states[:3]:
        clean = _bare(patch, st)
        rig = Rig(patch)
        rig.first = patch.orig
        rig.before, rig.screen, mem = clean, clean, bytearray(st[0])
        mem[SCREEN_ALL[0]:SCREEN_ALL[1]] = clean
        o = rig.o
        for k in range(n):
            o.memory[RAM:] = mem[RAM:]
            _regs(o, st[1])
            hooklib.call(o, S('local.nodes.old'))
            x, y = rnd.randrange(0x200, 0xC00), rnd.randrange(0x500, 0x1200)     # not-address: a place in the room
            for j in range(rnd.randrange(1, 6)):
                o.memory[S('local.depth')] = rnd.choice((0x10, 0x40, 0x80, 0xC0, 0xF0))
                dx, dy = rnd.randrange(-0x180, 0x180), rnd.randrange(-0x200, 0x200)
                if j == 3:
                    a = JEWEL + 64 * rnd.randrange(4)
                    h, l = (x + dx) >> 8 & 15, (y + dy) >> 8
                    for q in range(2):
                        hooklib.call(o, S('local.pieces.put'), {2: 0, 3: 8, 4: a >> 8, 5: (a & 255) + 32 * q, 6: h, 7: l + q})
                else:
                    o.memory[S('local.figure.page')] = (FORMS >> 8) + (0 if j < 2 else 4 * rnd.randrange(1, 3))
                    h, d = (x + dx) & 0xFFFF, (y + dy) & 0xFFFF
                    hooklib.call(o, S('local.pieces.figure'), {4: d >> 8, 5: d & 255, 6: h >> 8, 7: h & 255})
            m = bytes(o.memory)
            q = list(st[1])
            q[RPC] = COMP
            was = places(rig)
            c['cases'] += 1
            c['pieces'] += 1
            for f in rig.both(m, q, k & 3):
                c[f.split(':')[0] + '!'] += 1
            left_behind(rig, was)
            for f in compare(rig, c):
                c[f + '!'] += 1
            c['most figures'] = max(c['most figures'], len(shown(rig)))
            mem = bytearray(rig.o.memory)
    return c


def whole_unit(patch, states, step=1):
    """Every form at every place across a cell and down a line of cells, in front of everything: the sprites show the whole
    picture, its body, its black and its outline, no pixel more or less."""
    c, st = collections.Counter(), states[0]
    clean = _bare(patch, st)
    rig = Rig(patch)
    rig.first = patch.orig
    peek, o = patch.orig.__getitem__, rig.o
    mem = bytearray(st[0])
    mem[SCREEN_ALL[0]:SCREEN_ALL[1]] = clean
    rig.before = rig.screen = clean
    for k in range(0, NFORM * 16 * 8, step):
        form, x, y = k // 128, k // 8 % 16, k % 8
        o.memory[RAM:] = mem[RAM:]
        _regs(o, st[1])
        hooklib.call(o, S('local.nodes.old'))
        o.memory[S('local.depth')] = 0xFE                    # not-address: in front of all
        roll = [peek(FORMS + FORM_SIZE * f + 1) for f in range(NFORM)].index(o.memory[FORMS + 1])
        o.memory[S('local.figure.page')] = (FORMS >> 8) + 4 * ((form - roll) % NFORM)
        h, d = 0x700 + 16 * x, 0xE00 + 32 * y                # not-address: column 7, row 14 (counted from 1): inside every room
        hooklib.call(o, S('local.pieces.figure'), {4: d >> 8, 5: d & 255, 6: h >> 8, 7: h & 255})
        q = list(st[1])
        q[RPC] = COMP
        c['cases'] += 1
        for f in rig.both(bytes(o.memory), q):
            c[f.split(':')[0] + '!'] += 1
        for f in compare(rig, c):
            c[f + '!'] += 1
        if rig.screen[:SCREEN_ALL[1] - SCREEN_ALL[0] - hwaddr.ATTR_SIZE] != clean[:SCREEN_ALL[1] - SCREEN_ALL[0] - hwaddr.ATTR_SIZE]:
            c['a figure on the build\'s own screen!'] += 1
        want = [[0, 0, 0] for _ in range(192)]
        left, top = 112 + (x & 8), 104 + y                   # not-address: its picture's first pixel; the 8 places lie in the picture
        for (i, j), v in values(peek, 8 * form + x % 8).items():
            want[top + j][{BODY: 0, BLACK: 1, RING: 2}[v]] |= 1 << 255 - (left + i)
        if layer(rig.nm) != want:
            c['a figure not shown whole, or its outline not one pixel!'] += 1
        mem = bytearray(o.memory)
    return c


def stand_unit(patch, states):
    """The game empties its list (a jewel is taken) and draws one piece of the flash: a figure away from that cell stands, as its pixels do
    in the original; one whose cell it is goes."""
    c = collections.Counter()
    for st in states:
        for under in (False, True):
            rig, clean = Rig(patch), _bare(patch, st)
            rig.first, rig.before, rig.screen = patch.orig, clean, clean
            mem = bytearray(st[0])
            mem[SCREEN_ALL[0]:SCREEN_ALL[1]] = clean
            rig.both(bytes(mem), st[1])
            was, o = places(rig), rig.o
            cells = [(x, y) for y in range(24) for x in range(16) if o.memory[S('map.cells') + 128 * y + 8 * x] != 0xFE]      # not-address: cells of the room, 128 bytes a row
            on = {e: [(x, y) for x, y in cells if a - 2 < 2 * x < a + w and top - 8 < 8 * y < top + 16] for e, (_, top, a, w) in was.items()}
            pick = [p for v in on.values() for p in v] if under else [p for p in cells if not any(p in v for v in on.values())]
            if not pick or not was:
                continue
            x, y = pick[len(pick) // 2]
            hooklib.call(o, S('local.nodes.reset'))
            hooklib.call(o, S('local.pieces.put'), {2: 0, 3: 8, 4: S('local.gfx.flash') >> 8, 5: 0, 6: x, 7: y + 1})
            q = list(st[1])
            q[RPC] = COMP
            c['cases'] += 1
            for f in rig.both(bytes(o.memory), q):
                c[f.split(':')[0] + '!'] += 1
            for gone in left_behind(rig, was):
                c['a figure gone whose cells still stand!'] += 1
            for f in compare(rig, c):
                c[f + '!'] += 1
            c['figures that stood'] += len([e for e in was if e in places(rig)])
            c['figures that went'] += len([e for e in was if e not in places(rig)])
    return c


def irq_unit(patch, state, n=16):
    """The game's interrupt taken at n places inside the compositor's hooks: the same sprites, patterns, memory and registers."""
    import random
    c, rnd, want = collections.Counter(), random.Random(84), None
    mem, regs, screen = state
    for k in range(n + 1):
        rig = Rig(patch)
        rig.first = patch.orig
        rig.load(mem, regs)
        R, ops, m = rig.sim.registers, rig.sim.opcodes, rig.sim.memory
        at, i, sp = set(rnd.sample(range(1, 9000), 3)) if k else set(), 0, regs[RSP] + 2
        while R[RSP] != sp:
            i += 1
            if i in at:
                pc, back = R[RPC], R[RSP]
                m[back - 2], m[back - 1], R[RSP], R[RPC] = pc & 255, pc >> 8, back - 2, S('irq.handler')
                while R[RPC] != pc or R[RSP] != back:
                    ops[m[R[RPC]]]()
            ops[m[R[RPC]]]()
        out = bytearray(m)
        out[sp - STACK:sp] = bytes(STACK)
        got = [list(a) for a in rig.nm.attrs], bytes(rig.nm.pattern), bytes(out), [R[j] for j in hooklib.CMP]
        want = want or got
        c['cases'] += bool(k)
        if got != want:
            c['an interrupt in a hook changed the result!'] += 1
    return c


def unit_tests(patch, states, neg=None, n=12):
    c = collections.Counter()
    if not states:
        c['no state collected!'] = 1
        return c
    for name, u in (('hides', hide_unit(patch, states)), ('rows', row_unit(patch, states)), ('characters', char_unit(patch, states)),
                    ('boxes', box_unit(patch, states)), ('break-up', break_unit(patch, states)), ('list emptied', stand_unit(patch, states)), ('crowds', crowd_unit(patch, states, n)), ('whole figures', whole_unit(patch, states, max(1, 60 // n))), ('interrupts', irq_unit(patch, states[-1]))):
        c['%s: cases' % name] = u['cases']
        if not u['cases']:
            c['%s: no case ran!' % name] = 1
        c.update({'%s: %s' % (name, k): v for k, v in u.items() if k.endswith('!')})
    return c


def negative_patches(patch):
    """[(what is broken, build)]: each must fail the unit cases or the replay."""
    page, ram, s = bytes(patch.page_code), patch.ram_code, patch.syms

    def swap(code, old, new):
        if code.count(old) != 1:
            raise ValueError('negative control: %s found %d times' % (old.hex(), code.count(old)))
        return code.replace(old, new)

    def at(sym, new):
        k = s[sym] - CODE
        return page[:k] + new + page[k + len(new):]
    P = lambda **k: Patch(cmap={}, **k)     # noqa: E731
    return [('figures left in the cells', P(skip=(S('local.copy.call'),))),
            ('scenery in front does not cut a figure', P(skip=(S('local.cell.tile'),))),
            ('figures kept on a cleared screen', P(skip=(CLEAR,))),
            ('figures not cut by a room painted over them', P(skip=(ROW_END,))),
            ('a text does not cut the figures', P(skip=(CHAR,))),
            ('sprites never shown', P(page_code=swap(page, b'\x06\xC0\xDD\x7E\x00', b'\x06\x40\xDD\x7E\x00'))),
            ('patterns written while shown', P(page_code=swap(page, b'\xEE\x02\xDD\x77', b'\xEE\x00\xDD\x77'))),
            ('sprites changed under the beam', P(page_code=swap(page, b'\xD1\xE1\xB7\x28', b'\xD1\xE1\x18\x18'))),
            ('28 MHz not given back', P(page_code=swap(page, b'\x3A\x01\x01\xED\x92\x07', b'\x3A\x01\x01\0\0\0'))),
            ('no wait for the original\'s time', P(page_code=swap(page, b'\x3A\x01\x01\xCD', b'\x3A\x01\x01\x21'))),
            ('R one off', P(ram_code=swap(ram, b'\xC6\xEA\xAD', b'\xC6\xEB\xAD'))),
            ('a figure gone whose cells still stand', P(page_code=at('touched', b'\x37\xC9'))),
            ('no outline beside a cell\'s edge', P(page_code=at('rim', b'\xC9'))),
            ('covered pixels taken from no figure drawn before', P(page_code=at('behind', b'\xC9')))]


VIS_METHOD = ('at every drawn moment of the replay the 768 cells of the screen: the original\'s cells that show a pixel of a figure (in the '
              'room\'s ink), and the build\'s cells whose own screen still holds one')


def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=6)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['updates']:
        fails['no update reached: nothing verified'] = 1
    say('Verify    : %s  %d frames, %d updates, %d rooms, %d screens cleared, %d characters, %d pictures compared (%d figure pixels; craft %d, enemies %d, jewels %d) -> %s' % (
        os.path.basename(r), c['frames'], c['updates'], c['rooms painted'], c['screens cleared'], c['characters'], c['pictures compared'],
        c['figure pixels compared'], c['craft shown'], c['enemy shown'], c['jewel shown'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:300]))
    say('Pace      : %s; %d pattern bytes uploaded in %d updates; most figures %d, stack %d' % (
        ', '.join('%s %s' % (k, v) for k, v in sorted(c.items()) if k.startswith('T a call')), c['pattern bytes'], c['updates'], c['most figures'], c['deepest hook stack']))
    say('Left      : %d pixels the original left behind where a figure stood (its list emptied), %d scenery pixels its masks clear outside the outline' % (
        c['pixels the original leaves behind'], c['scenery pixels the game\'s mask clears']))
    if not first:
        return not fails
    vis = 768 * c['pictures compared'], c['cells still holding a figure'], c['cells the original gives a figure']      # not-address: cells of a screen
    vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis)
    say('Visible   : %d cells checked, %d still hold a figure, %d in the original -> %s' % (*vis, vc['status']))
    if vc['status'] != 'pass':
        fails['visible colour cells'] = 1
    u = unit_tests(patch, states, n=12 if quick else 60)
    fails.update({k: v for k, v in u.items() if k.endswith('!')})
    say('Unit      : %s' % ', '.join('%s %d' % kv for kv in sorted(u.items())))
    outcome = {}
    for name, q in negative_patches(patch):
        _applied(q)
        k = [k for k, v in unit_tests(q, states, n=4).items() if k.endswith('!')] if states else []
        if not k:
            k = [k for k in verify(q, r, stop=min(quick or 2600, 2600))[0] if k.endswith('!')]
        outcome[name] = bool(k)
        say('Negative  : %s: %s' % (name, 'caught (%s)' % k[0] if k else 'MISSED'))
    runchecks.negatives(runchecks.RUN, outcome)
    if not all(outcome.values()):
        fails['negative control missed'] = 1
    if fails:
        say('Failed    : %s' % str(fails)[:600])
    return not fails


_SNAP = []


def _applied(p):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(_SNAP[0]))
    return p


def auto(a, z80, name, out, say):
    _SNAP[:] = [z80]
    say('Game      : %s' % name)
    say('Engine    : spindizzy (craft, enemies and jewels as sprites, cut by the game\'s own compositor)')
    ok = build(z80, out, name, say)[1]
    patch = Patch()
    ok = build(z80, out, name + '_sprites', say, patch)[1] and ok
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}, f, indent=1)
    rz = list(a.rzx or [])
    if not rz:
        say('Verify    : no recording: build only, nothing verified')
    for i, r in enumerate(rz):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def _main(argv):
    """python -m nexclash.spindizzy sheet SPRITE_BUILD.nex STEM: the painting sheet of the build's own game memory."""
    from . import recolour as rc
    if len(argv) != 3 or argv[0] != 'sheet':
        raise SystemExit(_main.__doc__)
    print('%d figures' % sheets(rc.nex_peek(open(argv[1], 'rb').read()), argv[2]))


if __name__ == '__main__':
    import sys
    _main(sys.argv[1:])
