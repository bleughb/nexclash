"""Pippo (Mastertronic 1986, 48K) - engine 'pippo': the player and everything that moves on the board as hardware sprites, the
board on the ULA. Facts and decisions: games/pippo.md; hooks: asm/pippo_hooks.asm; places: docs/sites/pippo.json.

The game draws its 9 records into a buffer and copies the buffer to the screen every 4 or 5 frames. The build gives the plotter
the game's own blank picture (same time, bare board), notes picture and place, and shows the sprites when the copy is done; then it
draws the pictures into the buffer after all, so the game's memory is the original's again. Between two views a sprite glides over
the game's 4-pixel steps.

verify() replays the original; every pass and every interrupt also runs on the patched game from the same state: registers (R
included) and memory equal, the sprites where the records say, and the original's own buffer explained pixel by pixel by the
build's buffer and the sprites over it.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figmask, figoutline, hooklib, hwaddr, runchecks, scenerypaint, seethrough, sitetable, tailplace, visiblecheck
from . import recolour as rc

ENGINE = 'pippo'
T = sitetable.load(ENGINE)
S = T.site
PICTURE, IRQ, SHOWN = S('local.figure.picture'), S('irq.handler'), S('local.copy.done')
BUBBLE, PLAY_END, LEVEL = S('local.bubble.figures'), S('local.play.end'), S('local.level.build')
WIPE, NOISE, BOARD_DONE = S('local.wipe.call'), S('local.noise'), S('local.board.done')
HALF, PAUSE, SECOND = S('local.wipe.half'), S('local.wipe.pause'), S('local.wipe.second')
RINGS = 0xFFF0                                  # not-address: the change's 16 rings of colour, outside first
ROW_DONE = HALF - 6, HALF + 6                   # not-address: a step's row of colour cells just written, upper and lower half
FIRST_ROW_T, CELL_ROW_T = 14336, 1792           # not-address: T from the interrupt to the picture's first line; 8 lines
HANDLER_T = 1500                                # not-address: the ROM's interrupt handler, about
BANNERS = {True: (8, 56, 240, 104), False: (24, 56, 232, 104)}      # not-address: BONUS, GAME OVER: left, top, right, bottom
STEPS = 16                                      # not-address: asm STEPS
FRAME_T = 69888                                 # not-address: T a frame
INT_LINE, PICTURE_LINES = 248, 192              # not-address: the interrupt's line, the picture's height (48K timing)
DRAW = S('local.pass.draw')
DRAWN = DRAW + 8                                # not-address: past the draws and the LD A,1
RECORDS, PICS, BLANK = S('local.records'), S('local.picture.table'), S('local.blank.picture')
BUFFER = S('buffer.base')
MASKBUF = (0x9A00, 0x9AFF)                      # not-address: page of the player's shifted picture (0xA34D), a drawing buffer
READY, COUNT = S('local.view.ready'), S('local.frame.count')
COLUMN, ROW = S('local.bubble.column'), S('local.bubble.row')
TABLES = 0x0039                                 # not-address: ROM: where the handler goes on to read the keys
IRQ_END = {TABLES, SHOWN + 4}                   # not-address: that, or the handler's EI
ROM_ORG = 0x386E                                # not-address: the alt ROM image's free area
ALT_PAGE, PAT_BANK, PAT_BANKS = 24, 13, 3       # not-address: page of the hooks (25 the state page), banks of the patterns
STATE, PAT_PAGE, SLOT3 = 25, 26, 11             # not-address: asm STATE, PAT_PAGE, SLOT3
V_MOV, V_GLIDE, V_WIPE, LOG, FIG, ATTR, T_POSE, T_TYPE = 0x13, 0x17, 0x1B, 0x100, 0x200, 0x300, 0x500, 0x700    # not-address: places in the state page, as asm
STATE_CODE = 0x800                              # not-address: asm STATE_CODE
NPIC, PIC_LEN, SIDE = 69, 72, 24                # not-address: pictures of the table, bytes each, pixels a side
PLAYER_PICS, THING_PICS = (3, 4, 5), tuple(range(9, 66))        # not-address: picture numbers
SPRITE_PICS = PLAYER_PICS + THING_PICS
MARGIN = 4                                      # not-address: pixels round a picture in its 32 x 32 block
PIC_MD5 = '2e5371a7ffe98937d0e7c9420877ae84'                            # the 69 pictures
SPRING, SPRINGS = 7, 72                         # not-address: asm SPRING, SPRINGS
WHEEL, CUT = 11, (43, 48, 49, 50)               # not-address: the wheel's type; pictures the box cuts off (dollar, pencils)
MAX_CLEARANCE = 64                              # not-address: stack bytes below SP a hook may leave different
SITES_HOOK = {PICTURE: 3, IRQ: 3, SHOWN: 3, BUBBLE: 3, PLAY_END: 3, LEVEL: 3, PAUSE: 3, NOISE: 3}      # not-address: bytes of game code each hook covers
INTERIORS = {a + k for a, n in SITES_HOOK.items() for k in range(1, n)}
PCS = {DRAW, IRQ, BUBBLE, PLAY_END, LEVEL, WIPE, SECOND, NOISE} | INTERIORS
CMP = hooklib.CMP_R                             # every register, R included
BODY = OUTLINE = 0x00                           # not-address: black
P_BODY, P_INSIDE, P_OUTLINE = 9, 4, 5           # not-address: the player's palette entries, which follow the board (asm board)
INKS = (0, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)      # not-address: asm inks
TILES, BOARD = S('local.board.colours'), S('local.board.map')
V_FIX = 0x1D                                    # not-address: asm V_FIX
# type: (paint name, what it is, fixed colour RRRGGGBB)
TYPES = {1: ('player', 'the player', 0x00), 3: ('hat_face', 'grinning hat face', 0xFC), 4: ('capsule', 'capsule', 0xE3),
         5: ('son', 'the son', 0x16), 6: ('saucer', 'flying hat', 0xB4), 7: ('spring', 'spring', 0x1F), 8: ('ball', 'ball', 0x1C),
         9: ('helmet', 'helmet', 0xE0), 10: ('tin', 'tin', 0x14), 11: ('wheel', 'wheel', 0xFF), 12: ('boot', 'boot', 0xA0),
         13: ('scissors', 'scissors', 0x1F), 14: ('dollar', 'dollar', 0x1C), 15: ('barrel', 'barrel', 0xA2),
         16: ('pencils', 'pencils', 0xFC), 17: ('one', 'figure 1', 0xE3), 18: ('two', 'figure 2', 0x1C),
         19: ('three', 'figure 3', 0x1F), 20: ('four', 'figure 4', 0xFC), 21: ('clock', 'clock', 0xFF),
         22: ('burst', 'burst', 0x9A)}         # its own pictures stay on the board: the colour is for its time as a spring


def pal_at(t):
    """The place of a type's colour in the sprite palette: offset type / 8, number 8 + type % 8."""
    return 16 * (t >> 3) + 8 + (t & 7)


def _figpal():
    pal = bytearray(256)
    for k in range(3):
        pal[16 * k + 2], pal[16 * k + 3] = BODY, OUTLINE
    for t, v in TYPES.items():
        pal[pal_at(t)] = v[2]
    pal[P_INSIDE] = pal[P_OUTLINE] = 0xB6       # not-address: till the first view
    return bytes(pal)


FIGPAL = _figpal()
COLOURS = os.path.join(rc.HERE, 'docs', 'profiles', ENGINE + '_colours.json')
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'note': 'one colour a figure type (%s): RRRGGGBB, 0 the default' % ', '.join(v[0] for v in TYPES.values())}
PAINT_KEYS = {v[0]: pal_at(t) for t, v in TYPES.items()}
PAINT_KEYS.update(player_inside=P_INSIDE, player_outline=P_OUTLINE)
FOLLOW = ('player', 'player_inside', 'player_outline')          # bits of V_FIX: painted, the entry no longer follows the board
scenery_map = scenerypaint.ula_map              # the board: the screen's own cells
STEPS_MENU = 'Original movement steps'
STEPS_WHAT = 'figures move in the game\'s 4-pixel steps; the default build glides them over'
VIS_METHOD = ('every colour cell of the screen after every view: the converted build against the original; cells checked = the '
              'cells the view\'s sprites show in')
VIS_ZERO = 'the plotters write pixels only: a figure takes the colours of the board tiles it crosses'


def figpal(cmap=None):
    """FIGPAL with a colour map's figure types changed."""
    pal = bytearray(FIGPAL)
    for k, e in (cmap or {}).items():
        if k not in PAINT_KEYS:
            raise ValueError('no figure type %r (types: %s)' % (k, ', '.join(PAINT_KEYS)))
        c = set(e[2])
        if len(c) != 1 or not 0 <= min(c) <= 255:
            raise ValueError('%s: one colour (0-255) for the whole figure, got %s' % (k, sorted(c)))
        if min(c):                              # 0: the default
            pal[PAINT_KEYS[k]] = min(c)
    return bytes(pal)


def fixed(cmap):
    """V_FIX for a colour map."""
    return sum(1 << i for i, k in enumerate(FOLLOW) if min((cmap or {}).get(k, (0, 0, (0,)))[2]))


def load_colours():
    """The build's colour map ({} = FIGPAL)."""
    from . import coloursheet
    return coloursheet.load(rc.build_colours_path(COLOURS))


def _raw(peek):
    return bytes(peek(PICS + i) for i in range(NPIC * PIC_LEN))


def colour_identity(peek):
    """What a paint file's keys mean: the figure types of the picture table these bytes hold."""
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'figure type, one RRRGGGBB colour (1)',
            'inputs': hashlib.md5(_raw(peek)).hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """A sprite build with the figure types' colours of cmap ({}: the defaults): the start-up palette changes, nothing else."""
    b = rc.banks(nex)
    prof = load_profile()['hooks']
    setup = bytes.fromhex(prof['setup'])
    k = int(prof['syms']['figpal'], 16) - int(prof['syms']['setup'], 16)
    for bank, data in b.items():                # the stub's bank: found by the start-up code in it
        at = data.find(setup[:k])
        if at >= 0:
            break
    else:
        raise ValueError('not a Pippo sprite build of this version (its start-up code is not there)')
    new, page = bytearray(data), bytearray(b[ALT_PAGE // 2])
    new[at + k:at + k + len(FIGPAL)] = figpal(cmap)
    page[0x2000 + V_FIX] = fixed(cmap)          # not-address: the state page is the bank's second half
    out, changed = rc.splice(nex, {bank: bytes(new), ALT_PAGE // 2: bytes(page)})
    return out, {'banks changed': changed}


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 48K view the sites table reads (the converter's snapshot has no machine field)."""
    machine = '48K'

    def __init__(self, ram):
        self.memory = bytes(hwaddr.SCREEN) + bytes(ram)


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


def is_pippo(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if snap.is128:
            return False
        snap = _View(flat_of(snap))
    return T.accepts(snap)


# ---- the pictures --------------------------------------------------------------------------------------------------------

def ink_of(peek, p):
    """{(x, y)} the ink pixels of picture p, 24 x 24."""
    return {(8 * c + x, y) for y in range(SIDE) for c in range(3) for x in range(8)
            if peek(PICS + p * PIC_LEN + 3 * y + c) >> (7 - x) & 1}


def body_of(p, ink):
    """The opaque pixels of picture p: its ink and all paper its lines enclose. Open: the spaces between the wheel's spokes. The
    dollar's middle pose and the pencils are cut off by the picture's edge, which closes them."""
    wall = {(x, y) for y in (-1, SIDE) for x in range(SIDE)} if p in CUT else set()
    out, todo = set(), [(-1, -1), (SIDE, SIDE), (-1, SIDE), (SIDE, -1)]
    while todo:
        q = todo.pop()
        if q in out or q in ink or q in wall or not (-1 <= q[0] <= SIDE and -1 <= q[1] <= SIDE):
            continue
        out.add(q)
        todo += [(q[0] + a, q[1] + b) for a, b in figoutline.NEAR4]
    body = {(x, y) for x in range(SIDE) for y in range(SIDE)} - out
    if p // 3 == WHEEL:
        parts = figmask._regions(body - ink)
        for r in parts:
            if len(r) < max(map(len, parts)):
                body -= r
    return body


def solid(p, ink, outline=True, paper=True):
    """{(x, y): 1 ink / 2 paper inside the body / 3 outline}."""
    body = body_of(p, ink)
    d = {q: 1 if q in ink else 2 for q in body if paper or q in ink}
    if outline:
        d.update(dict.fromkeys(figoutline.outline(body), 3))
    return d


def pattern_banks(pics):
    """{picture: {(x, y): 1-3}} -> {bank: bytes}: 512 bytes a picture (4 tiles, left to right, top to bottom), 4-bit."""
    data = bytearray(hwaddr.BANK_SIZE * PAT_BANKS)
    places = [(p, d, 8 + (p // 3 & 7)) for p, d in pics.items()]
    places += [(SPRINGS + 3 * k + j, pics[3 * SPRING + j], 8 + k) for k in range(8) for j in range(3)]     # a thing that is a spring for a while
    for p, d, own in places:
        for (x, y), v in d.items():
            X, Y = x + MARGIN, y + MARGIN
            at = p * 512 + ((Y >> 4) * 2 + (X >> 4)) * 128 + (Y & 15) * 8 + ((X & 15) >> 1)
            v = {2: P_INSIDE, 3: P_OUTLINE}.get(v, v) if p in PLAYER_PICS else v
            data[at] |= (own if v == 1 else v) << (0 if X & 1 else 4)
    return {PAT_BANK + k: bytes(data[k * hwaddr.BANK_SIZE:(k + 1) * hwaddr.BANK_SIZE]) for k in range(PAT_BANKS)}


def state_page(glide=True, code=b''):
    page = bytearray(0x2000)
    page[STATE_CODE:STATE_CODE + len(code)] = code
    page[V_GLIDE] = int(glide)
    for n in range(9):                          # not-address: the records
        f, spr = FIG + 16 * n, 4 * (n - 1) if n else 32         # the player in front, then the later record
        page[f + 10], page[f + 11] = (ATTR + 5 * spr) & 255, (ATTR + 5 * spr) >> 8
        page[f + 12], page[f + 13] = spr, 3 * n
        for k in range(4):
            page[ATTR + 5 * (spr + k) + 3] = 0x40           # not-address: hidden, 5 bytes
    for p in range(NPIC):
        page[T_TYPE + p] = p // 3 if p in SPRITE_PICS else 0x80         # not-address: bit 7: stays on the board
    for p in range(SPRINGS + 24):               # not-address: the pictures and the spring's 24
        page[T_POSE + p] = p % 3
    return page


class Patch:
    name = 'Pippo: the player and the things on the board -> hardware sprites (alt ROM hooks)'
    hook_page_data = b''
    uses_printer_buffer = keep_printer_buffer = True        # the game reads there (0x5B04 on)

    def __init__(self, outline=True, original=False, glide=True, cmap=None, rom_code=None, state_code=None, skip=(), extra=(), break_page=None, solidf=solid):
        from .build import rom48
        self.prof = load_profile()
        h = self.prof['hooks']
        self.outline, self.original, self.glide = outline, original, glide
        self.skip, self.break_page, self.solidf = skip, break_page, solidf      # negative controls only
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.state_code = state_code or bytes.fromhex(h['state'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        o = self.syms['figpal'] - self.syms['setup']
        if self.stub_extra[o:o + len(FIGPAL)] != FIGPAL:
            raise ValueError('asm figpal differs from FIGPAL (the fixed colours)')
        cmap = load_colours() if cmap is None else cmap
        self.pal, self.fix = figpal(cmap), fixed(cmap)
        self.stub_extra = self.stub_extra[:o] + self.pal + self.stub_extra[o + len(FIGPAL):]
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 + 100 > 0x3D00:   # not-address: the end of the ROM's free area
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 120]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        to = lambda op, s: bytes((op,)) + self.syms[s].to_bytes(2, 'little')
        want = ((PICTURE, 'local.figure.picture', 0xC3, 'e_fig'), (IRQ, 'irq.handler', 0xC3, 'e_tick'),
                (SHOWN, 'local.copy.done', 0xC3, 'e_show'), (BUBBLE, 'local.bubble.figures', 0xCD, 'e_bub'),
                (PLAY_END, 'local.play.end', 0xC3, 'e_end'), (LEVEL, 'local.level.build', 0xC3, 'e_level'),
                (HALF, 'local.wipe.half', 0xC3, 'e_half'), (S('local.wipe.whole'), 'local.wipe.whole', 0x21, 'e_half'),
                (S('local.wipe.menu'), 'local.wipe.menu', 0x21, 'e_menu'), (PAUSE, 'local.wipe.pause', 0xCD, 'e_delay'), (NOISE, 'local.noise', 0xC3, 'e_noise'))
        self.sites = [(a, T.expected(n)[:3], to(op, e)) for a, n, op, e in want if e not in skip] + list(extra)
        self.sites = [(a, old[:1], new[:1]) if a == HALF else (a, old, new) for a, old, new in self.sites]     # the game writes the other two bytes itself
        self.pics, self.extra_banks = {}, {}

    def pictures(self, peek):
        return {p: self.solidf(p, ink_of(peek, p), self.outline, not self.original) for p in SPRITE_PICS}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Pippo: a 48K state is expected')
        ram = bytearray(flat_of(snap))
        view = _View(ram)
        bad = T.check(view)
        if bad:
            raise ValueError('not the Pippo dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        peek = view.memory.__getitem__
        if hashlib.md5(_raw(peek)).hexdigest() != PIC_MD5:
            raise ValueError('the figure pictures are not the expected ones')
        self.pics = self.pictures(peek)
        self.ref = {p: solid(p, ink_of(peek, p), self.outline, not self.original) for p in SPRITE_PICS}     # what verify expects
        state = state_page(self.glide, self.state_code)
        state[V_FIX] = self.fix
        if self.break_page:
            self.break_page(state)
        self.state = bytes(state)
        self.extra_banks = dict(pattern_banks(self.pics))
        n = hwaddr.BANK_SIZE
        for a, _old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.tail_place = None
        tailplace.place(self, snap)
        self.extra_banks[ALT_PAGE // 2] = self.page + self.state


# ---- machines for one event ----------------------------------------------------------------------------------------------

def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


class Ns:
    """The Next side that lasts from event to event: sprite attributes, sprite memory, NextReg 7, the state page, and the
    model of what must be shown (view: the figures drawn and not yet shown; glide: each record's sprite)."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(hwaddr.BANK_SIZE)
        self.nr = {7: 0}
        self.pal = bytearray(patch.pal)         # the sprite palette as the hooks leave it
        self.own = [patch.pal[k] for k in (P_BODY, P_INSIDE, P_OUTLINE)]        # what the player's three entries must be
        self.cell = None                        # the cell of the screen under his middle
        self.state = bytearray(patch.state)
        self.view = None                        # (figures {n: (picture, x, y, type)}, original buffer, build buffer, others (n, x, y))
        self.apart = {}                         # {address: byte} where the build's memory differs until the view is shown
        self.shown = None                       # the last view shown: the original's buffer, the build's
        self.after = None                       # the original's memory after the last event (the unit cases go on from it)
        self.bubble = None                      # the bubble's rectangle, till its view is shown
        self.message, self.wiped = None, 0      # what lies over the figures: a banner's or bubble's rectangle, steps of a picture change
        self.glide = {}                         # n: [picture, x, y, sprite x, sprite y, dx, dy, left, type]
        self.due = None                         # (address, value): the colour byte the screen must have at the next interrupt (map_colours)

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs, q.pattern, q.nr = [list(a) for a in self.attrs], bytearray(self.pattern), dict(self.nr)
        q.state, q.view, q.glide = bytearray(self.state), self.view, {k: list(v) for k, v in self.glide.items()}
        q.apart, q.message, q.wiped, q.after, q.bubble = self.apart, self.message, self.wiped, self.after, self.bubble
        q.cell, q.shown, q.pal, q.own, q.due = self.cell, self.shown, bytearray(self.pal), list(self.own), self.due
        return q


class _Nm(hooklib.NextModel):
    """NextModel plus the MMU: the state page at slot 0 or 3, the pattern pages at slot 3 (the state page may be at
    both: an interrupt inside the picture hook)."""

    def __init__(self, sim, ns, patch, **kw):
        self.ns, self.patch = ns, patch
        self.held, self.under, self.bad, self.beam = {}, {}, [], set()
        hooklib.NextModel.__init__(self, sim, **kw)
        self.attrs, self.pattern, self.nr = ns.attrs, ns.pattern, ns.nr

    def write_port(self, regs, port, value, *x):
        if port & 0xFF in (0x57, 0x5B):         # a sprite's place or picture changes: at which line of the picture
            self.beam.add((self.line(), port & 0xFF))
        hooklib.NextModel.write_port(self, regs, port, value, *x)

    def nextreg(self, reg, v):
        m = self.sim.memory
        if reg == 0x41 and self.nr.get(0x40) in (P_BODY, P_INSIDE, P_OUTLINE):
            self.ns.pal[self.nr[0x40]] = v
        elif reg in (0x41, 0x43, 0x44, 0x15):
            self.bad.append('NextReg %02X written in play' % reg)     # the other colours are set once, at start-up
        if reg in (0x50, 0x53):
            lo = 0 if reg == 0x50 else 0x6000                # not-address: slot 0 / slot 3
            home = 0xFF if reg == 0x50 else SLOT3
            if reg in self.held:                             # what is mapped goes back to its page
                if self.held[reg] == STATE:
                    self.ns.state[:] = m[lo:lo + 0x2000]
                    if list(self.held.values()).count(STATE) > 1:            # the other view of it
                        o = 0x6000 - lo                                      # not-address: as above
                        m[o:o + 0x2000] = self.ns.state
                m[lo:lo + 0x2000] = self.under.pop(reg)
                del self.held[reg]
            if v != home:
                if v == STATE:
                    if STATE in self.held.values():
                        o = 0x6000 - lo                      # not-address: as above
                        self.ns.state[:] = m[o:o + 0x2000]
                    page = self.ns.state
                else:
                    k = v - PAT_PAGE
                    b = self.patch.extra_banks.get(PAT_BANK + (k >> 1)) if k >= 0 else None
                    page = b and b[(k & 1) * 0x2000:(k & 1) * 0x2000 + 0x2000]
                if page is None:
                    self.bad.append('MMU %02X = %d' % (reg, v))
                else:
                    self.under[reg] = m[lo:lo + 0x2000]
                    m[lo:lo + 0x2000] = page
                    self.held[reg] = v
        hooklib.NextModel.nextreg(self, reg, v)


def patched_mem(patch, mem):
    p = bytearray(mem)
    p[0x2000:hwaddr.SCREEN] = patch.page
    for a, _old, new in patch.sites:
        p[a:a + len(new)] = new
    return p


def _run(sim, stop, each=None, limit=600000):   # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    for _ in range(limit):
        if stop(R):
            return True
        if each:
            each(R, mem)
        ops[mem[R[24]]]()
    return False


def _pair(patch, mem, R, ns, end, speed=0, each=None, inject=None, apart=None, line=0):
    """The original and the patched game (its memory with the bytes `apart`) from one state to `end` with the stack where it must be. -> (original simulator, patched
    simulator, model, T original, T patched in 3.5 MHz T, failures)."""
    from .simpool import machine
    f = []
    so = machine(_rw(), bytearray(mem), list(R), 'o', copy=True)
    t0 = so.registers[25]
    if not _run(so, end, each):
        f.append('the original did not reach the end')
    pm = patched_mem(patch, mem)
    for a, v in (apart or {}).items():
        pm[a] = v
    sp = machine(_rw(), pm, list(R), 'p', copy=True)
    sp.int_active = 0                           # no interrupt comes here: LD A,I must not read as if one had just been taken
    ns.nr[7] = speed
    nm = _Nm(sp, ns, patch, speed=speed, line=line)
    t1 = nm.now()
    try:
        if not _run(sp, end, inject and inject(sp, nm)):
            f.append('the patched game did not reach the end')
    except Exception as e:                      # a model failure is a failure of the case
        f.append('patched code raised %s' % str(e)[:100])
    f += nm.bad
    if nm.held:
        f.append(('a page left mapped', dict(nm.held)))
    if ns.nr[7] != speed:
        f.append(('speed not given back', ns.nr[7], speed))
    f += [k for k in nm.c if k.endswith('!') and nm.c[k] and k != 'upload into a shown pattern!']
    diff = [k for k in list(CMP) + [24] if so.registers[k] != sp.registers[k]]
    if diff:
        f.append(('registers differ', diff, [so.registers[k] for k in diff], [sp.registers[k] for k in diff]))
    return so, sp, nm, so.registers[25] - t0, nm.now() - t1, f


def _mem_diff(patch, so, sp, sp0, skip=()):
    """Addresses of the RAM where the two games differ, without the patched sites, the dead stack and the ranges of skip."""
    x, y = bytes(so.memory[hwaddr.SCREEN:]), bytes(sp.memory[hwaddr.SCREEN:])
    if x == y:
        return []
    own = {a + i for a, _o, new in patch.sites for i in range(len(new))}
    out = []
    for b in range(0, len(x), 256):
        if x[b:b + 256] != y[b:b + 256]:
            out += [hwaddr.SCREEN + i for i in range(b, b + 256) if x[i] != y[i]]
    return [a for a in out if a not in own and not 0 < (sp0 - a) & 0xFFFF <= MAX_CLEARANCE and not any(lo <= a <= hi for lo, hi in skip)]


BUF_END = BUFFER + hwaddr.SCREEN_SIZE - 1
DRAW_BUFFERS = ((BUFFER, BUF_END), MASKBUF)


def _figs(seen, patch):
    """The figures the build must show, from the original's own calls (n, picture, x, y, B, type)."""
    return {n: (p, x, y, t) for n, p, x, y, b, t in seen if b and p in SPRITE_PICS}


def _noted(ns):
    """The figures in the hooks' LOG: {n: (picture, x, y, type)}; the pictures left on the board are noted too, for the redraw."""
    log = {n: tuple(ns.state[LOG + 5 * n:LOG + 5 * n + 4]) for n in range(9)}       # not-address: records
    return {n: v for n, v in log.items() if v[0] in SPRITE_PICS}


def draw_event(patch, mem, R, ns, speed=0, end=None, inject=None, skip=DRAW_BUFFERS):
    """The draws of one pass, original and patched, from one state. ns.view = what the next copy must show. -> (failures, T over)."""
    seen = []

    def note(r, m):
        if r[24] == PICTURE:
            ix = r[8] << 8 | r[9]
            seen.append(((ix - RECORDS) // 5, ((r[6] << 8 | r[7]) - PICS) // PIC_LEN, m[ix + 2], m[ix + 3], r[2], m[ix]))
    sp0 = R[12]
    end = end or (lambda r: r[24] == DRAWN and r[12] == sp0)
    so, sp, nm, t_o, t_n, f = _pair(patch, mem, R, ns, end, speed, note, inject)
    md = _mem_diff(patch, so, sp, sp0, skip)
    if md:
        f.append(('memory differs', len(md), ['%04X' % a for a in md[:6]]))
    figs = _figs(seen, patch)
    got = _noted(ns)
    ns.after = bytes(so.memory)
    ns.apart = {a: sp.memory[a] for a in _mem_diff(patch, so, sp, sp0) if a >= BUFFER}
    if got != figs:
        f.append(('the figures noted are not the ones drawn', got, figs))
    ns.view = (figs, bytes(so.memory[BUFFER:BUF_END + 1]), bytes(sp.memory[BUFFER:BUF_END + 1]),
               [(n, x, y) for n, p, x, y, b, _t in seen if b and n not in figs])
    return f, t_n - t_o / (1.0, 2.0, 4.0, nm.fast)[speed], seen


def model_show(ns, figs, glide):
    """The model's sprites when a view is shown: a figure of the same type one step on starts at its old place."""
    new = {}
    for n, (p, x, y, t) in figs.items():
        o = ns.glide.get(n)
        g = [p, x, y, 4 * x, 4 * y, 0, 0, 0, t]
        if glide and o and o[8] == t and abs(x - o[1]) <= 1 and abs(y - o[2]) <= 1 and (x, y) != (o[1], o[2]):
            g[3:8] = [4 * o[1], 4 * o[2], x - o[1], y - o[2], 4]
        new[n] = g
    ns.glide = new
    model_tick(ns)


def model_tick(ns):
    for g in ns.glide.values():
        if g[7]:
            g[3], g[4], g[7] = g[3] + g[5], g[4] + g[6], g[7] - 1


def board_colours(patch, ns, mem, view=False):
    """The player's colours: ink and paper of the cell under his middle on the original's screen; over a hole and off the board they
    stay. view: a new one is shown, he may have another place."""
    if view:
        if 0 not in ns.glide:
            return
        _p, x, y = ns.glide[0][:3]
        r, k = (4 * y + 12) >> 3, (4 * x + 12) >> 3                     # not-address: his middle, in cells
        if not (0 <= r >> 2 < 5 and 0 <= (k - 1) >> 2 < 7):             # not-address: the board
            return
        ns.cell = r, k
    if not ns.cell:
        return
    r, k = ns.cell
    if not mem[BOARD + 7 * (r >> 2) + ((k - 1) >> 2)]:                  # not-address: a hole
        return
    v = mem[hwaddr.ATTR + 32 * r + k]
    new = INKS[v & 7 | v >> 3 & 8], INKS[v >> 3 & 15], INKS[v >> 3 & 15]
    ns.own = [ns.own[i] if patch.fix >> i & 1 else new[i] for i in range(3)]


def map_colours(patch, ns, mem):
    """The game's map has a tile's new number up to one interrupt before the screen has its colour, and the build reads the map.
    -> (the player's colours by the map, (address, value) of the colour byte still to come), or None where the two agree."""
    if not ns.cell:
        return None
    r, k = ns.cell
    t, a = mem[BOARD + 7 * (r >> 2) + ((k - 1) >> 2)], hwaddr.ATTR + 32 * r + k     # not-address: as board_colours
    v = mem[TILES + t]
    if not t or v == mem[a]:
        return None
    new = INKS[v & 7 | v >> 3 & 8], INKS[v >> 3 & 15], INKS[v >> 3 & 15]
    return [ns.own[i] if patch.fix >> i & 1 else new[i] for i in range(3)], (a, v)


def expected_pixels(patch, places, rects=(), own=None):
    """{(x, y): colour} the sprites must show: places = [(picture, x, y, type)] back to front, on the screen.
    The colour is the record's type's, also while the thing is a spring. rects: what lies over them (over())."""
    out = {}
    for p, x, y, t in places:
        c = {1: patch.pal[pal_at(t)], 2: BODY, 3: OUTLINE}
        if t == 1 and p in PLAYER_PICS:
            c = dict(zip((1, 2, 3), own))
        for (a, b), v in patch.ref[p].items():
            q = x + a, y + b
            if 0 <= q[0] < 256 and 0 <= q[1] < 192 and not any(l <= q[0] < r and t0 <= q[1] < e for l, t0, r, e in rects):
                out[q] = c[v]
    return out


def sprite_pixels(ns, pal):
    """{(x, y): RRRGGGBB} the visible 4-bit sprites show on the screen, higher sprite numbers on top."""
    out = {}
    for a in ns.attrs:
        if not a[3] & 0x80:
            continue
        X, Y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        base, off = ((a[3] & 63) << 1 | a[4] >> 6 & 1) * 128, 16 * (a[2] >> 4)
        four = a[3] & 0x40 and a[4] & 0x80
        for j in range(16):
            for i in range(16):
                b = ns.pattern[base + j * 8 + (i >> 1)]
                v = b >> 4 if not i & 1 else b & 15
                q = X + i - 32, Y + j - 32
                if v and 0 <= q[0] < 256 and 0 <= q[1] < 192:
                    out[q] = pal[off + v] if four else -1
    return out


def order(figs):
    return [n for n in sorted(figs) if n] + [n for n in figs if not n]


def over(ns):
    """The rectangles that lie over the figures: [(left, top, right, bottom)]."""
    out = [ns.message] if ns.message else []
    k = 8 * ns.wiped
    return out + ([(128 - k, max(0, 96 - k), 128 + k, 96 + k)] if k else [])         # not-address: rings of cells from the middle


def explained(patch, figs, orig, build, others=(), rects=()):
    """The original's buffer against the build's buffer and the sprites at their final places: every ink pixel missing from the
    board is under a sprite, every sprite's ink is ink of the original (not where a later 24 x 24 picture wiped it), and the build's
    board has no pixel the original does not. others: (n, x, y) of the pictures left on the board, which wipe their place too.
    -> (failures, pixels compared)."""
    bit = lambda buf, x, y: buf[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3] >> (7 - (x & 7)) & 1
    cover, ink = set(), {}
    seq = order(figs)
    clear = lambda q: not any(a <= q[0] < c and b <= q[1] < d for a, b, c, d in rects)
    for n in seq:
        p, x, y, _t = figs[n]
        cover |= set(filter(clear, ((4 * x + a, 4 * y + b) for a, b in patch.ref[p])))
        ink[n] = set(filter(clear, ((4 * x + a, 4 * y + b) for (a, b), v in patch.ref[p].items() if v == 1)))
    lost = extra = wrong = 0
    for k in range(hwaddr.SCREEN_SIZE):
        if orig[k] != build[k]:
            y = (k >> 5 & 0xC0) | (k >> 8 & 7) | (k >> 2 & 0x38)
            for i in range(8):
                o, b = orig[k] >> (7 - i) & 1, build[k] >> (7 - i) & 1
                q = (k & 31) * 8 + i, y
                lost += o and not b and q not in cover
                extra += b and not o
    wipes = [(n, x, y) for n, (_p, x, y, _t) in figs.items() if n] + [o for o in others if o[0]]
    for n in seq:
        later = [(4 * x & ~7, 4 * y, (4 * x & ~7) + (32 if x & 1 else 24), 4 * y + 24) for m, x, y in wipes if m > n]
        for x, y in ink[n]:
            if 0 <= x < 256 and 0 <= y < 192 and not bit(orig, x, y) and not any(a <= x < c and b <= y < d for a, b, c, d in later):
                wrong += 1
    f = []
    if lost:
        f.append(('ink of the original that neither the board nor a sprite shows', lost))
    if extra:
        f.append(('the build\'s board has pixels the original does not', extra))
    if wrong:
        f.append(('a sprite shows ink where the original has none', wrong))
    return f, sum(map(len, ink.values()))


def irq_event(patch, mem, R, ns, speed=0, full=True, bubble=False):
    """One interrupt from the handler's entry (bubble: the bubble's view is not put back into the buffer). -> (failures, info)."""
    f, info = [], {}
    copies = mem[COUNT] >= 2 and mem[READY] == 1
    sp0 = R[12]
    so, sp, nm, t_o, t_n, f = _pair(patch, mem, R, ns, lambda r: r[24] in IRQ_END, speed, apart=ns.apart, line=INT_LINE)
    info['T'] = t_n - t_o / (1.0, 2.0, 4.0, nm.fast)[speed]
    info['copy'] = copies
    # (the bubble's view: five or more things under it are still being cut at the first lines; no sprite moves there)
    seen = sorted(n for n, port in nm.beam if n < PICTURE_LINES and (port == 0x57 or not bubble))      # not-address: the attribute port
    if seen:
        f.append(('sprites change while the picture is being shown', 'lines %d-%d' % (seen[0], seen[-1])))
    ns.after = bytes(so.memory)
    md = _mem_diff(patch, so, sp, sp0)
    if copies and ns.view:                      # the screen shows the build's own board; the game's memory is the original's again
        md = [a for a in md if a >= hwaddr.ATTR or sp.memory[a] != ns.view[2][a - hwaddr.SCREEN]]
        ns.apart = {}
        if bubble:
            md = [a for a in md if not any(lo <= a <= hi for lo, hi in DRAW_BUFFERS)]
    elif not copies:
        md = [a for a in md if a not in ns.apart]
    if md:
        f.append(('memory or screen differs', len(md), ['%04X' % a for a in md[:6]]))
    if ns.due and so.memory[ns.due[0]] != ns.due[1]:
        f.append(('the player has a colour his tile did not get', '%04X' % ns.due[0]))
    ns.due = None
    model_tick(ns)
    board_colours(patch, ns, so.memory)         # a tile can get another colour between two views
    if copies:
        if ns.view is None:                     # the recording's first copy, its draws not seen
            return f, info
        figs, orig, build, others = ns.view
        ns.view, ns.shown = None, (orig, build)
        model_show(ns, figs, patch.glide)
        board_colours(patch, ns, so.memory, True)
        ns.message, ns.wiped = ns.bubble if bubble else None, 0
        g, n = explained(patch, figs, orig, build, others, over(ns))
        f += g
        A0 = hwaddr.ATTR - hwaddr.SCREEN
        info.update(figs=figs, pixels=n)
        places = [(ns.glide[k][0], ns.glide[k][3], ns.glide[k][4], ns.glide[k][8]) for k in order(ns.glide)]
        want = expected_pixels(patch, places, over(ns), ns.own)
        info['cells'] = {(y >> 3) * 32 + (x >> 3) for x, y in want}
        a = hwaddr.ATTR
        info['held'] = sum(1 for c in info['cells'] if so.memory[a + c] != sp.memory[a + c])
    elif ns.glide or any(a[3] & 0x80 for a in ns.attrs):
        if not full and not any(g[7] or g[5] or g[6] for g in ns.glide.values()):
            return f, info
        places = [(ns.glide[k][0], ns.glide[k][3], ns.glide[k][4], ns.glide[k][8]) for k in order(ns.glide)]
        want = expected_pixels(patch, places, over(ns), ns.own)
    else:
        return f, info
    got = sprite_pixels(ns, ns.pal)
    if want != got:
        new = map_colours(patch, ns, so.memory)
        if new and expected_pixels(patch, places, over(ns), new[0]) == got:
            ns.due = new[1]                     # the next interrupt must show it
            info['early'] = 1
            return f, info
        bad = [q for q in set(want) | set(got) if want.get(q) != got.get(q)]
        col = sum(1 for q in bad if q in want and q in got)
        f.append(('sprite pixels differ from the figures', len(bad), 'colour only' if col == len(bad) else 'shape or place'))
    return f, info


def torn(rows):
    """rows: the time of a picture change step's interrupt, then of each row of colour cells as it is finished. Does the beam meet the
    step half drawn: a frame whose rows are partly the new step's, partly the old one's?"""
    for n in range(4):                          # not-address: frames a step can take
        new = [t - rows[0] + HANDLER_T < n * FRAME_T + FIRST_ROW_T + CELL_ROW_T * k for k, t in enumerate(rows[1:])]
        if any(new) and not all(new):
            return True
    return False


def end_event(patch, mem, R, ns, pc, speed=0):
    """Play ends (a banner comes over the last view), a level is built, a step of the picture change, the noise: the sprites stay as
    long as the original shows its figures, cut by what is drawn over them. -> failures."""
    sp0 = R[12]
    end = {PLAY_END: lambda r: r[12] == sp0 + 2, LEVEL: lambda r: r[24] == LEVEL + 5 and r[12] == sp0,
           WIPE: lambda r: r[24] == PAUSE + 3 and r[12] == sp0,
           SECOND: lambda r: r[24] == SECOND + 6 and r[12] == sp0, NOISE: lambda r: r[24] == NOISE + 3 and r[12] == sp0}[pc]

    def past_halt(r, m):                        # the step waits for an interrupt: none comes here
        if m[r[24]] == 0x76:
            r[24] += 1
    late, rows = [], {'orig': [], 'mine': []}

    def original(r, m):
        if m[r[24]] == 0x76:
            rows['orig'] = [r[25]]
        elif r[24] in ROW_DONE:
            rows['orig'].append(r[25])
        past_halt(r, m)

    def half_way(sim, model):
        """With 12 of a step's 24 rows of cells written, a figure that ends above is cut by this step, the others by the last."""
        def each(r, m):
            if m[r[24]] == 0x76:
                rows['mine'] = [model.now()]
            elif r[24] in ROW_DONE:
                rows['mine'].append(model.now())
            past_halt(r, m)
            if r[24] == HALF + 3 and pc == WIPE and ns.glide:
                got = sprite_pixels(ns, ns.pal)
                q = ns.copy()
                q.wiped += 1
                for k in order(ns.glide):
                    g = ns.glide[k]
                    want = expected_pixels(patch, [(g[0], g[3], g[4], g[8])], over(q if g[4] + 24 < 96 else ns), ns.own)    # not-address: the middle line
                    alone = [(a, b) for a, b in expected_pixels(patch, [(g[0], g[3], g[4], g[8])], (), ns.own) if not any(k != n and h[3] - 4 <= a < h[3] + 28 and h[4] - 4 <= b < h[4] + 28 for n, h in ns.glide.items())]
                    if any(got.get(a) != want.get(a) for a in alone):
                        late.append(k)
        return each
    bare = {}
    if pc == NOISE and ns.glide and ns.shown:   # the build's screen: the board without its figures, the banner over both
        l, t0, e, b0 = ns.message or (0, 0, 0, 0)
        for k in range(hwaddr.SCREEN_SIZE):
            y, x = (k >> 5 & 0xC0) | (k >> 8 & 7) | (k >> 2 & 0x38), 8 * (k & 31)
            if ns.shown[0][k] != ns.shown[1][k] and not (l <= x < e and t0 <= y < b0):
                bare[hwaddr.SCREEN + k] = ns.shown[1][k]
    so, sp, nm, t_o, t_n, f = _pair(patch, mem, R, ns, end, speed, original, half_way, apart=bare)
    if pc in (WIPE, SECOND) and speed == 0:
        if not (-15000 if ns.state[V_WIPE] < 13 else -60000) < t_n - t_o < 2500:        # not-address: T: what a step can differ and keep its number of frames
            f.append(('a picture change step does not keep its time', round(t_n - t_o)))
        if torn(rows['mine']) and not torn(rows['orig']):
            f.append('a frame shows two steps of the picture change')
    if late:
        f.append(('the picture change has passed a figure that is not cut yet', late))
    ns.after = bytes(so.memory)
    if any(n < PICTURE_LINES and port == 0x57 for n, port in nm.beam) and pc in (PLAY_END, LEVEL):     # not-address: the attribute port
        f.append('sprites move while the picture is being shown')
    if pc in (WIPE, SECOND):                    # what it leaves in the registers is loaded again
        f = [k for k in f if not (_name(k) == 'registers differ' and not set(k[1]) - {4, 5, 6, 7})]
    md = _mem_diff(patch, so, sp, sp0)
    if md:
        f.append(('memory differs', len(md), ['%04X' % a for a in md[:4]]))
    if pc in (PLAY_END, LEVEL):
        for g in ns.glide.values():
            g[3], g[4], g[7] = 4 * g[1], 4 * g[2], 0
        ns.view = None
    if pc == PLAY_END:
        ns.message = BANNERS[mem[sp0] | mem[sp0 + 1] << 8 == BOARD_DONE]
    elif pc == WIPE and ns.glide:
        ns.wiped += 1
    if pc == NOISE or ns.wiped >= STEPS:
        ns.glide = {}
    if ns.state[V_MOV] or any(ns.state[LOG + 5 * n] or ns.state[FIG + 16 * n + 8] for n in range(9)) and pc != NOISE:
        f.append('a view or a glide left waiting')
    want = expected_pixels(patch, [(ns.glide[k][0], ns.glide[k][3], ns.glide[k][4], ns.glide[k][8]) for k in order(ns.glide)], over(ns), ns.own)
    got = sprite_pixels(ns, ns.pal)
    if want != got:
        bad = [q for q in set(want) | set(got) if want.get(q) != got.get(q)]
        f.append(('sprites differ from the figures and what lies over them', len(bad), min(bad), max(bad)))
    return f


def bubble_event(patch, mem, R, ns, speed=0):
    """The view with the speech bubble, to its ready mark: the player is no sprite, the bubble lies over the others."""
    sp0 = R[12]
    screen = ((hwaddr.SCREEN, hwaddr.ATTR - 1),)            # the game shows the bare figures' view at once, the sprites follow
    fl, _t, seen = draw_event(patch, mem, R, ns, speed, lambda r: r[24] == DRAWN and r[12] == sp0, skip=DRAW_BUFFERS + screen)
    fl = [k for k in fl if not (isinstance(k, tuple) and (k[0].startswith('the figures noted') or k[0] == 'registers differ' and k[1] == [1]))]
    figs = {n: v for n, v in _figs(seen, patch).items() if n}
    bx, by = 8 * mem[COLUMN] + 3, 8 * mem[ROW] + 1                              # not-address: 0xA3E9-0xA3F5
    fl_ = mem[RECORDS + 1]
    if not fl_ & 0x70:                                                          # not-address: 0xA2C5
        bx, by = bx + (fl_ & 1) - (fl_ >> 1 & 1), by + (fl_ >> 2 & 1) - (fl_ >> 3 & 1)
    left = 4 * bx & ~7
    ns.bubble = left, 4 * by, left + (32 if bx & 1 else 24), 4 * by + 24       # not-address: whole cells are written
    got = _noted(ns)
    if got != figs:
        fl.append(('the figures noted are not the ones beside the player', got, figs))
    ns.view = (figs,) + ns.view[1:3] + (ns.view[3] + [(9, bx, by)],)
    return fl, sum(1 for v in figs.values() if abs(v[1] - bx) < 6 and abs(v[2] - by) < 6)       # not-address: 24 pixels


def _name(k):
    return k if isinstance(k, str) else k[0]


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original (C simulator); each pass's draws, each interrupt and each end of play also run on the patched game from
    the same state. -> (Counter, examples[, states])."""
    from . import rzx as RZ
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    ns, frame, over = Ns(patch), [0], collections.Counter()
    hits, bubble = collections.Counter(), [False]

    def on_pc(pc, sim):
        hits[pc] += 1
        if pc in INTERIORS:
            return
        R, mem = list(sim.registers), bytearray(sim.memory)
        if pc == DRAW:
            what, (fl, t, seen) = 'pass', draw_event(patch, mem, R, ns)
            over['draw'] += t
            c['figures noted'] += len(ns.view[0])
            new = sorted({v[3] for v in ns.view[0].values()} - set(TYPES))
            if new:
                fl = list(fl) + [('a figure type TYPES does not name', new)]
            for v in seen:
                c['pictures drawn %s' % ('by the build as sprites' if v[1] in SPRITE_PICS else 'left on the board')] += 1
            if collect and len(ns.view[0]) > c['most figures collected'] and c['states collected'] < 6 * collect:
                c['states collected'] += 1
                c['most figures collected'] = len(ns.view[0])
                states.append((R, bytes(mem)))
        elif pc == IRQ:
            what, (fl, info) = 'interrupt', irq_event(patch, mem, R, ns, full=c['interrupts'] % 8 == 0, bubble=bubble[0])
            if info['copy']:
                bubble[0] = False
            over['copy' if info['copy'] else 'tick'] += info['T']
            c['interrupts with the player\'s colour one before his tile\'s'] += info.get('early', 0)
            if 'figs' in info:
                c['views shown'] += 1
                c['figure pixels compared'] += info['pixels']
                c['visible colour cells checked'] += len(info['cells'])
                c['visible colour cells holding a figure colour'] += info['held']
                c['most figures in a view'] = max(c['most figures in a view'], len(info['figs']))
                for p, _x, _y, t in info['figs'].values():
                    c['views with: %s' % (TYPES[t][1] if t in TYPES else 'type %d, not named' % t)] += 1
                    c['views with a thing that is a spring for a while'] += p // 3 == SPRING != t
        elif pc == BUBBLE:
            what, (fl, _n) = 'bubble', bubble_event(patch, mem, R, ns)
            bubble[0] = True
        else:
            what = {PLAY_END: 'end of play', LEVEL: 'level build', WIPE: 'picture change step', SECOND: 'picture change step, new picture', NOISE: 'noise'}[pc]
            c['picture change steps with figures on'] += pc == WIPE and bool(ns.glide)
            fl = end_event(patch, mem, R, ns, pc)
        c[{'pass': 'passes', 'bubble': 'bubble views', 'interrupt': 'interrupts'}.get(what, what)] += 1
        for k in fl:
            k0 = '%s: %s' % (what, _name(k))
            c[k0 + '!'] += 1
            if len(ex[k0]) < 5:
                ex[k0].append((frame[0],) + (tuple(k[1:]) if isinstance(k, tuple) else ()))

    def frame_end(sim):
        frame[0] += 1
    fc, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    for a, n in SITES_HOOK.items():
        for k in range(1, n):
            if hits[a + k] > hits[a] and a in PCS or a == SHOWN and hits[a + k] > c['interrupts']:
                c['jump into a patched instruction (%X)!' % (a + k)] += 1
    c['frames'] = fc
    if c['passes']:
        c['T a pass over the original: draws'] = round(over['draw'] / c['passes'])
        c['T a pass over the original: interrupts'] = round((over['tick'] + over['copy']) / c['passes'])
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

def _record(mem, n, t, x, y, pose, flags=0):
    """Record n = a thing of type t at (x, y) that the next pass draws in this pose, standing still."""
    a = RECORDS + 5 * n
    mem[a:a + 5] = bytes([t, flags, x, y, {0: 2, 1: 1, 2: 4}[pose]])           # not-address: the timer, one taken off, AND 3


def _then_copy(mem, R):
    """The state at the handler's entry with that view ready to be copied."""
    m, r = bytearray(mem), list(R)
    m[READY], m[COUNT] = 1, 2
    r[24] = IRQ
    r[12] = (r[12] - 2) & 0xFFFF
    m[r[12]], m[r[12] + 1] = DRAWN & 255, DRAWN >> 8
    return m, r


def picture_cases(patch, state, every=1):
    """Every picture of the build, eight at a time and the player with them, over the board and at its edges, drawn, shown and
    glided on, at the four speeds; then the same records one step further."""
    c = collections.Counter()
    R, mem0 = state
    things = [(t, k) for t in TYPES if t != 1 for k in range(3)]
    spots = ((3, 1), (57, 41), (26, 17), (27, 18), (50, 2), (4, 40), (35, 30), (36, 9))
    for i in range(0, len(things), 8):
        if (i // 8) % every:
            continue
        ns = Ns(patch)
        for move in (0, 1, 2, 3):                           # 3: every thing a spring for a while
            mem = bytearray(mem0)
            mem[RECORDS:RECORDS + 45] = bytes(45)           # not-address: nine records
            _record(mem, 0, 1, 27 + move, 17, (i // 8) % 3)
            for j, (t, k) in enumerate(things[i:i + 8]):
                x, y = spots[(j + i // 8) % 8]
                if move == 2 and j == i // 8 % 8:           # one thing gone
                    continue
                _record(mem, j + 1, t, x - (move if x > 30 else 0), y - (move if y > 30 else 0), k, 0x20 if move == 3 else 0)
            speed = (i // 8 + move) % 4
            fl, _t, _s = draw_event(patch, mem, R, ns, speed)
            m2, r2 = _then_copy(ns.after, R)
            f2, _i = irq_event(patch, m2, r2, ns, speed)
            fl += f2
            for _k in range(3 if move else 1):              # the interrupts till the next view
                m3 = bytearray(m2)
                m3[READY], m3[COUNT] = 0, _k
                f3, _i = irq_event(patch, m3, r2, ns, speed)
                fl += f3
            c['picture cases'] += 1
            for k in fl:
                c['pictures %d-%d, speed %d: %s FAIL!' % (i, i + 7, speed, _name(k))] += 1
    return c


LEVELS = ((0x30, 0x38, 0x38), (0x38, 0x78, 0x78), (0x07, 0x0F, 0x0F), (0x30, 0x28, 0x28), (0x18, 0x68, 0x38), (0x28, 0x70, 0x30),
          (0x43, 0x7B, 0x3B), (0x20, 0x28, 0x18), (0x03, 0x33, 0x33))           # not-address: the tile colours of the recording's levels


def board_cases(patch, state):
    """The player on every tile, and between tiles, of a board in each level's colours, holes in it: his colours are his tile's."""
    c = collections.Counter()
    R, mem0 = state
    n = 0
    for i, level in enumerate(LEVELS):
        ns = Ns(patch)                                      # a level starts with no figure on
        for x in range(1 + i % 3, 56, 3):                   # not-address: units of 4 pixels
            mem, y = bytearray(mem0), (1 + 5 * x + i) % 37
            n += 1
            mem[TILES + 1:TILES + 4] = bytes(level)
            for k in range(35):                             # not-address: tiles
                v = mem[BOARD + k] = (k * 5 + n) % 4
                for r in range(4):
                    a = hwaddr.ATTR + 32 * (4 * (k // 7) + r) + 1 + 4 * (k % 7)
                    mem[a:a + 4] = bytes([level[v - 1] if v else 0]) * 4
            mem[RECORDS:RECORDS + 45] = bytes(45)           # not-address: nine records
            _record(mem, 0, 1, x, y, n % 3)
            fl, _t, _s = draw_event(patch, mem, R, ns, n % 4)
            m2, r2 = _then_copy(ns.after, R)
            f2, _i = irq_event(patch, m2, r2, ns, n % 4)
            m3 = bytearray(m2)                              # then his tile gets another colour, no view with it
            m3[READY], m3[COUNT] = 0, 0
            r, t = (y + 3) >> 3, (x + 1) >> 3               # not-address: his tile
            if r < 5 and t < 7 and m3[BOARD + 7 * r + t]:
                v = m3[BOARD + 7 * r + t] = m3[BOARD + 7 * r + t] % 3 + 1
                for k in range(4):
                    a = hwaddr.ATTR + 32 * (4 * r + k) + 1 + 4 * t
                    m3[a:a + 4] = bytes([level[v - 1]]) * 4
            f2 += irq_event(patch, m3, r2, ns, n % 4)[0]
            c['board colour cases'] += 1
            for k in fl + f2:
                c['board colours: %s FAIL!' % _name(k)] += 1
        for got_it in (True, False):                        # the map one interrupt before the screen: fine if the screen follows, else a fault
            ns, mem = Ns(patch), bytearray(mem)
            mem[RECORDS:RECORDS + 45] = bytes(45)           # not-address: nine records
            _record(mem, 0, 1, 9, 9, 0)                     # not-address: over tile 8 of the map
            v = mem[BOARD + 8] = 1
            cells = [hwaddr.ATTR + 32 * (4 + r) + 5 + k for r in range(4) for k in range(4)]        # not-address: that tile's
            for a in cells:
                mem[a] = level[1]                           # still the colour of tile 2
            fl, _t, _s = draw_event(patch, mem, R, ns)
            m2, r2 = _then_copy(ns.after, R)
            f1, info = irq_event(patch, m2, r2, ns)
            m3 = bytearray(m2)
            m3[READY], m3[COUNT] = 0, 0
            for a in cells if got_it else ():
                m3[a] = level[v - 1]
            f2 = [_name(k) for k in irq_event(patch, m3, r2, ns)[0]]
            c['board colour cases'] += 1
            if fl or f1 or not info.get('early') or (f2 != [] if got_it else 'the player has a colour his tile did not get' not in f2):
                c['board colours: the map before the screen, %s FAIL!' % ('screen follows' if got_it else 'screen does not follow')] += 1
    return c


def way_cases(patch, state):
    """Every way through the picture hook, on its own: registers, R and memory to the plotter's call."""
    c = collections.Counter()
    R, mem = state
    for p in range(NPIC):
        for b in (0, 5):
            for r7 in (0x05, 0x7F, 0x83):
                r = list(R)
                a = PICS + PIC_LEN * p
                r[24], r[2], r[3], r[0], r[6], r[7], r[15] = PICTURE, b, 7, p, a >> 8, a & 255, r7      # not-address: B, C, A, HL, R
                r[8], r[9] = (RECORDS + 20) >> 8, (RECORDS + 20) & 255                                  # not-address: IX
                ns = Ns(patch)
                so, sp, _nm, _a, _b, f = _pair(patch, mem, r, ns, lambda q: q[24] == PICTURE + 6)
                f = [k for k in f if _name(k) != 'registers differ']
                fig = b and p in SPRITE_PICS
                want = list(so.registers)
                if fig:
                    want[6], want[7] = BLANK >> 8, BLANK & 255                                          # not-address: HL
                bad = [k for k in list(CMP) + [24] if want[k] != sp.registers[k] and k not in (0, 1)]   # A, F: loaded and compared next
                if bad:
                    f.append(('registers after the picture hook', bad))
                if bool(ns.state[LOG + 20]) != bool(b and p) or _mem_diff(patch, so, sp, r[12]):
                    f.append('noted wrongly, or memory differs')
                c['picture hook ways'] += 1
                for k in f:
                    c['picture %d, B %d: %s FAIL!' % (p, b, _name(k))] += 1
    return c


def bubble_cases(patch, state):
    """The speech bubble's view: things under the bubble, things beside it, the player's four directions; then the copy."""
    c = collections.Counter()
    R, mem0 = state
    touched = 0
    for i, flags in enumerate((0, 1, 2, 4, 8, 0x81, 0x10)):
        mem = bytearray(mem0)
        mem[RECORDS:RECORDS + 45] = bytes(45)               # not-address: nine records
        col, row = 1 + i % 4, 1 + i % 3
        mem[COLUMN], mem[ROW] = col, row
        bx, by = 8 * col + 3, 8 * row + 1
        _record(mem, 0, 1, bx, by, 0, flags)
        for n, (t, dx, dy) in enumerate(((8, 0, 0), (9, 3, -2), (12, 7, 7), (21, -4, 12), (3, 12, 0), (16, 6, 6)), 1):
            _record(mem, n, t, max(0, bx + dx), max(0, by + dy), n % 3)
        r = list(R)
        r[24], r[26] = BUBBLE, 0                            # not-address: PC, interrupts off
        r[12] = (r[12] - 2) & 0xFFFF
        mem[r[12]], mem[r[12] + 1] = DRAWN & 255, DRAWN >> 8
        ns = Ns(patch)
        for pose in range(3):                               # the views before it: every pose has been shown
            m0 = bytearray(mem)
            for n in range(1, 7):                           # not-address: the six things
                m0[RECORDS + 5 * n + 4] = {0: 2, 1: 1, 2: 4}[pose]              # not-address: as _record
            draw_event(patch, m0, R, ns, i % 4)
            irq_event(patch, *_then_copy(ns.after, R), ns, i % 4)
        fl, k = bubble_event(patch, mem, r, ns, i % 4)
        touched += k
        m2, r2 = _then_copy(ns.after, R)
        f2, _i = irq_event(patch, m2, r2, ns, i % 4, bubble=True)
        c['bubble cases'] += 1
        for k in fl + f2:
            c['bubble, flags %02X: %s FAIL!' % (flags, _name(k))] += 1
    if not touched:
        c['bubble: no thing lay under it FAIL!'] += 1
    return c


def interrupt_cases(patch, state):
    """An interrupt before every instruction of the picture hook, for a thing and the player: nothing changes but the counter."""
    c = collections.Counter()
    R, mem = state
    lo, hi = patch.syms['e_fig'], patch.syms['e_tick']
    n = [0]
    for figure in (0, 1):
        for k in range(60):                                 # not-address: more than the hook's instructions
            m = bytearray(mem)
            m[RECORDS:RECORDS + 45] = bytes(45)             # not-address: nine records
            _record(m, 3 * figure, 1 if not figure else 8, 20, 20, 1)
            m[COUNT], m[READY] = 0, 0
            seen, done = [0], [False]

            def inject(sim, nm):
                def each(r, mm):
                    if lo <= r[24] < hi and not done[0]:
                        if seen[0] == k:
                            done[0] = True
                            n[0] += 1
                            back = r[24]
                            keep = list(r)
                            r[12] = (r[12] - 2) & 0xFFFF
                            mm[r[12]], mm[r[12] + 1] = back & 255, back >> 8
                            sp0 = r[12]
                            r[24], r[26] = IRQ, 0
                            if not _run(sim, lambda q: q[24] == TABLES):
                                raise RuntimeError('the handler did not go on')
                            r15 = r[15]
                            # the rest of the handler: AF back, return
                            r[0], r[1] = mm[r[12] + 1], mm[r[12]]
                            if (r[12] + 2) & 0xFFFF != sp0:
                                raise RuntimeError('stack')
                            for q in (2, 3, 4, 5, 6, 7, 8, 9):
                                if r[q] != keep[q]:
                                    raise RuntimeError('register %d changed by the interrupt' % q)
                            r[12] = (r[12] + 4) & 0xFFFF
                            r[24], r[26] = back, 1
                            adds[0] = (r15 - keep[15]) & 0x7F
                            mm[COUNT] = 0
                        seen[0] += 1
                return each
            adds = [0]
            ns = Ns(patch)
            fl, _t, _s = draw_event(patch, m, R, ns, 0, inject=inject)
            fl = [q for q in fl if not (_name(q) == 'registers differ' and q[1] == [15]
                                        and ((q[3][0] - q[2][0]) & 0x7F) in (adds[0], 0))]      # R: the handler's own fetches
            c['interrupt cases'] += 1
            for q in fl:
                c['interrupt at instruction %d of the picture hook: %s FAIL!' % (k, _name(q))] += 1
            if not done[0]:
                break
    if not n[0]:
        c['no interrupt met the hook FAIL!'] += 1
    return c


def _shown_view(patch, state):
    """A view drawn and shown, the next one drawn: where the main program is when play ends. -> (Ns, registers)"""
    R, mem = state
    ns = Ns(patch)
    draw_event(patch, bytearray(mem), R, ns)
    m2, r2 = _then_copy(ns.after, R)
    irq_event(patch, m2, r2, ns)
    return ns, R


def _melts(patch, state):
    """GAME OVER, then the board turns to white lines and melts: the figures' pixels are in the picture, exactly as the original's."""
    ns, R = _shown_view(patch, state)
    m, e = bytearray(ns.after), list(R)
    e[24], e[12], e[26] = PLAY_END, (R[12] - 2) & 0xFFFF, 1        # not-address: PC, SP, IFF
    back = S('local.game.over')
    m[e[12]], m[e[12] + 1] = back & 255, back >> 8
    fl = end_event(patch, m, e, ns, PLAY_END)
    e = list(R)
    e[24], e[26] = NOISE, 1
    if not any(a[3] & 0x80 for a in ns.attrs):
        fl.append('no figure stood at the end of the game')
    return fl + end_event(patch, m, e, ns, NOISE)


def end_cases(patch, state):
    """Both ends of play and a lost life's level build, things all over the board: the banner over the sprites, then the whole picture
    change over what is left, at the four speeds."""
    c = collections.Counter()
    R, mem0 = state
    mem = bytearray(mem0)
    mem[RECORDS:RECORDS + 45] = bytes(45)                   # not-address: nine records
    for n, (t, x, y) in enumerate(((1, 27, 17), (8, 3, 1), (9, 51, 11), (12, 28, 24), (21, 3, 25), (11, 43, 17), (7, 52, 33), (14, 11, 10), (3, 20, 26))):
        _record(mem, n, t, x, y, n % 3)
    for i, back in enumerate((BOARD_DONE, S('local.game.over'), 0)):
        ns, R = _shown_view(patch, (R, mem))
        mem2 = bytearray(mem)                               # every thing one step on, shown: the glides have just begun
        for n in range(9):                                  # not-address: records
            mem2[RECORDS + 5 * n + 2] += 1
        fl = draw_event(patch, mem2, R, ns)[0]
        m2, r2 = _then_copy(ns.after, R)
        fl += irq_event(patch, m2, r2, ns)[0]
        if not back:                                        # a level can be built with a drawn view never shown
            fl += draw_event(patch, mem2, R, ns)[0]
        r, m = list(R), bytearray(ns.after)
        r[26] = 1                                           # not-address: IFF: play ends with interrupts on
        if back:
            e = list(r)
            e[24], e[12] = PLAY_END, (r[12] - 2) & 0xFFFF
            m[e[12]], m[e[12] + 1] = back & 255, back >> 8
            fl += end_event(patch, m, e, ns, PLAY_END, i)
        r[24] = LEVEL
        fl += end_event(patch, m, r, ns, LEVEL, i + 1)
        for k in range(24):                                 # not-address: the change's steps
            r[24], r[0] = WIPE, 0x40 | 9 * (k % 8)          # not-address: the step's colour, and the rings so far: 254 = left alone
            m[RINGS:RINGS + 16] = bytes([254] * max(0, 16 - k) + [0x40 | 9 * (j % 8) for j in range(max(0, k - 16), k)])
            fl += end_event(patch, m, r, ns, WIPE, (i + k) % 4)
        if any(a[3] & 0x80 for a in ns.attrs):
            fl.append('a sprite left on over the next picture')
        if i == 1:                                          # GAME OVER: the picture melts, no change of picture
            fl += _melts(patch, (R, mem))
        c['ends of play with a whole picture change'] += 1
        for q in fl:
            c['end of play %d: %s FAIL!' % (i, _name(q))] += 1
    return c


def setup_case(patch):
    """The start-up code run once: palette, clip window, sprites on, all of them off. -> failures."""
    from .simpool import machine
    from . import z80n
    code, org = patch.stub_extra, patch.syms['setup']
    m = bytearray(65536)
    m[org:org + len(code)] = code
    pal, clip, last, f = [], [], {}, []
    sim = machine(_rw(), m, None, 'x', copy=True)
    nm = hooklib.NextModel(sim)
    base = nm.nextreg

    def nextreg(reg, v):
        if reg == 0x41:                                     # not-address: NextREG 0x41, 0x19 below
            pal.append(v)
        elif reg == 0x19:
            clip.append(v)
        last[reg] = v
        base(reg, v)
    z80n.install(sim, nextreg)
    nm.attrs = [[0, 0, 0, 0xC0, 0] for _ in range(128)]
    r = sim.registers
    r[12], r[24] = 0xBFF0, org                              # not-address: a stack for the case
    if not _run(sim, lambda q: q[24] == 0):
        return ['the start-up code does not return']
    if bytes(pal) != patch.pal:
        f.append('the sprite palette is not the build\'s')
    if clip != [0, 255, 0, 191] or last.get(0x15) != 1 or any(a[3] & 0x80 for a in nm.attrs):
        f.append('clip window, sprite switch or hidden sprites wrong')
    return f


def unit_tests(patch, states, neg=None, every=1):
    """The collected passes again at the four speeds with the copy after them; every picture; every way through the picture hook;
    the bubble's view; interrupts inside the picture hook; the two hides; the start-up code."""
    c = collections.Counter()
    for R, mem in states:
        for speed in hooklib.CLOCKS:
            ns = Ns(patch)
            fl, _t, _s = draw_event(patch, bytearray(mem), R, ns, speed)
            m2, r2 = _then_copy(ns.after, R)
            f2, _i = irq_event(patch, m2, r2, ns, speed)
            c['passes at the four speeds'] += 1
            for k in fl + f2:
                c['pass at speed %d: %s FAIL!' % (speed, _name(k))] += 1
    if states:
        c.update(picture_cases(patch, states[-1], every))
        c.update(bubble_cases(patch, states[-1]))
        c.update(board_cases(patch, states[-1]))
        if every == 1:
            c.update(way_cases(patch, states[-1]))
            c.update(interrupt_cases(patch, states[-1]))

        c.update(end_cases(patch, states[-1]))

        def run(pc, st, speed):
            ns, R = _shown_view(patch, st)
            r = list(R)
            r[24] = pc
            ns.message = BANNERS[False]                     # the only way there with figures on: GAME OVER stands over the view
            fl = end_event(patch, bytearray(ns.after), r, ns, pc, speed)
            return [_name(k) for k in fl], [i for i, a in enumerate(ns.attrs) if a[3] & 0x80]
        c.update(hooklib.hide_cases(states[-1:], {NOISE: 'noise'}, run))
    for k in setup_case(patch):
        c['start-up: %s FAIL!' % k] += 1
    return c


def _diagonal(p, ink, outline=True, paper=True):
    d = solid(p, ink, outline, paper)
    for x, y in [q for q, v in d.items() if v != 3]:
        for dx, dy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            d.setdefault((x + dx, y + dy), 3)
    return d


def _two_pixels(p, ink, outline=True, paper=True):
    d = solid(p, ink, outline, paper)
    for x, y in [q for q, v in d.items() if v == 3]:
        for dx in (-1, 1):
            d.setdefault((x + dx, y), 3)
    return d


def _gaps_filled(p, ink, outline=True, paper=True):
    d = solid(p, ink, outline, paper)
    for y in {b for _a, b in d}:
        row = [a for a, b in d if b == y]
        for x in range(min(row), max(row)):
            d.setdefault((x, y), 2)
    return d


def _player_behind(state):
    for n in range(9):                                      # not-address: records
        f, spr = FIG + 16 * n, 4 * n
        state[f + 10], state[f + 11], state[f + 12] = (ATTR + 5 * spr) & 255, (ATTR + 5 * spr) >> 8, spr


def _no_glide(state):
    state[V_GLIDE] = 0


NEGATIVES = ('sprites never shown', 'another type\'s colour', 'a spring in the spring\'s own colour', 'one pixel to the right', 'figures left on the board too', 'old sprites not hidden',
             'speed left at 28 MHz', 'R not given back', 'pictures not put back into the buffer', 'banner under the figures',
             'bubble under the figures',
             'sprites set while the picture is shown', 'player behind the others', 'no glide', 'diagonal outline pixel', '2-px outline',
             'gaps filled', 'play\'s end not hooked', 'level build not hooked', 'picture change not hooked', 'figures cut a step late', 'a step drawn while the beam is there',
             'figures gone before the picture melts',
             'sprites left on over the noise', 'bubble view not hooked', 'the player\'s colours do not follow the board', 'the tile below taken for the player\'s',
             'a tile\'s new colour not followed')


def negative_patches(patch):
    blocks = {k + '_code': bytes.fromhex(patch.prof['hooks'][k]) for k in ('rom', 'state')}

    def rom(old, new):
        if sum(b.count(old) for b in blocks.values()) != 1:
            raise ValueError('negative control: %s found %d times' % (old.hex(), sum(b.count(old) for b in blocks.values())))
        return Patch(**{k: b.replace(old, new) for k, b in blocks.items()})
    blank = b'\x21' + BLANK.to_bytes(2, 'little')
    at = blocks['state_code'].index(b'\xF1\xC4')            # CALL Z,redraw / POP AF / CALL NZ,cut
    redraw = blocks['state_code'][at - 3:at + 1]
    cut = blocks['state_code'][at:at + 4]
    early = blocks['state_code'][6:9]                        # LD HL,EARLY
    make = {'sprites never shown': lambda: rom(b'\x87\xF6\xC0\x47', b'\x87\xF6\x40\x47'),
            'another type\'s colour': lambda: rom(b'\xE6\x38\x87', b'\xE6\x38\x00'),
            'a spring in the spring\'s own colour': lambda: rom(b'\xFE\x0E\x20', b'\xFE\x0E\x18'),
            'one pixel to the right': lambda: rom(b'\x7D\xC6\x1C', b'\x7D\xC6\x1D'),
            'figures left on the board too': lambda: rom(blank, b'\x00\x00\x00'),
            'old sprites not hidden': lambda: rom(b'\x06\x04\x36\x40', b'\x06\x04\x36\xC0'),
            'speed left at 28 MHz': lambda: rom(b'\x3A\x14\x00\xED\x92\x07', b'\x3A\x14\x00\x00\x00\x00'),
            'R not given back': lambda: rom(b'\xD6\x23\xAD', b'\xD6\x22\xAD'),
            'pictures not put back into the buffer': lambda: rom(redraw, b'\xDC' + redraw[1:]),
            'banner under the figures': lambda: rom(b'\x36\x58\x2C\x71', b'\x36\xD8\x2C\x71'),
            'bubble under the figures': lambda: rom(cut, b'\xF1\xDC' + cut[2:]),
            'sprites set while the picture is shown': lambda: rom(early, b'\x21\x01\x00'),
            'player behind the others': lambda: Patch(break_page=_player_behind),
            'no glide': lambda: Patch(break_page=_no_glide),
            'diagonal outline pixel': lambda: Patch(solidf=_diagonal), '2-px outline': lambda: Patch(solidf=_two_pixels),
            'gaps filled': lambda: Patch(solidf=_gaps_filled),
            'play\'s end not hooked': lambda: Patch(skip=('e_end',)),
            'level build not hooked': lambda: Patch(skip=('e_level',)),
            'picture change not hooked': lambda: Patch(skip=('e_half', 'e_menu', 'e_delay')),
            'figures cut a step late': lambda: rom(b'\xFE\x64\x3E\x01', b'\xFE\x00\x3E\x01'),
            'a step drawn while the beam is there': lambda: Patch(extra=((S('local.wipe.delay') - 5, b'\x01\x20\x03', b'\x01\x20\x00'),)),
            'figures gone before the picture melts': lambda: rom(b'\xCD' + patch.syms['melt'].to_bytes(2, 'little'), b'\x00\x00\x00'),
            'sprites left on over the noise': lambda: Patch(skip=('e_noise',)),
            'bubble view not hooked': lambda: Patch(skip=('e_bub',)),
            'the player\'s colours do not follow the board': lambda: rom(b'\xCD' + patch.syms['board'].to_bytes(2, 'little'), b'\x00\x00\x00'),
            'the tile below taken for the player\'s': lambda: rom(b'\xC6\x03\xE6\x38', b'\xC6\x0B\xE6\x38'),
            'a tile\'s new colour not followed': lambda: rom(b'\x3A\x32\x00\xBE\x28', b'\x3A\x32\x00\xBE\x18')}
    return [(n, make[n]()) for n in NEGATIVES]


def _applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(str(z80)))
    return p


OPTIONS = (('Sprites', '_sprites.nex', {}, None), ('No outline', '_nooutline.nex', {'outline': False}, figoutline.MENU),
           ('See-through', '_original.nex', {'original': True}, seethrough.MENU), ('Steps', '_steps.nex', {'glide': False}, STEPS_MENU))


class Plain(tailplace.PlainAltrom):
    """The plain build: Sinclair's ROM as its alt ROM. 0x692D reads the ROM's 0x386E and shows the 3-2-1-GO countdown (0xFB00) only where it is
    0xFF, which NextZXOS's ROM does not have there; so the start-up's register block stands higher in the free area and that byte stays."""
    name = 'plain conversion (alt ROM = Sinclair\'s ROM, 0x386E as the game reads it)'
    ORG = 0x3880                                # not-address: the ROM's free area


def build(z80, out, name, say=print):
    """The plain build, the sprite build and one build an option, each booted. -> (ok, [(label, menu line, patch)])."""
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    path = lambda end: os.path.join(str(out), name + end)
    plain = path('.nex')
    rom = Plain(keep_printer_buffer=True)
    zt.convert(str(z80), plain, None, True, quiet=True, patch=rom, keep_printer_buffer=True)
    bad = tailplace.boot_check(plain, str(z80), rom) + tailplace.boot_check(plain, str(z80), rom, nexload=True)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    ok, patches, toggles = not bad, [], {}
    for label, end, kw, menu in OPTIONS:
        p, f = Patch(**kw), path(end)
        zt.convert(str(z80), f, None, True, quiet=True, patch=p, keep_printer_buffer=True)
        b = tailplace.boot_check(f, str(z80), p) + tailplace.boot_check(f, str(z80), p, nexload=True)
        same = os.path.getsize(f) == os.path.getsize(path('_sprites.nex'))
        say('%-10s: %s  %s  boot %s%s' % (label, os.path.basename(f), md5(f), 'OK' if not b and same else 'MISMATCH %s' % str(b[:3])[:200],
                                         ' (NXC option: %s)' % menu if menu else ''))
        ok = ok and not b and same
        patches.append((label, menu, p))
        if menu == figoutline.MENU:
            toggles.update(figoutline.toggle(os.path.basename(f)))
        elif menu == seethrough.MENU:
            toggles.update(seethrough.toggle(os.path.basename(f)))
        elif menu:
            toggles[menu] = {'logic': False, 'what': STEPS_WHAT, 'default': os.path.basename(f), 'loading': None, 'colours': {}}
        else:
            say(tailplace.line(p.tail_place))
    with open(path('_outputs.json'), 'w') as f:
        json.dump({'default': os.path.basename(path('_sprites.nex')), 'plain': os.path.basename(plain), 'toggles': toggles}, f, indent=1)
    return ok, patches


NEG_FRAMES = 4500                               # not-address: frames of a negative control's replay (the first board starts at 3595)


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (player and things on the board as sprites, one fixed colour a type, the player the board\'s ink; the board on the ULA)' % ENGINE)
    ok, patches = build(z80, out, name, say)
    patch = patches[0][2]
    say('Colours   : %s; outline and paper inside a figure black; the player: ink and paper of the tile he stands on' % ', '.join('%s 0x%02X' % (v[1], patch.pal[pal_at(t)]) for t, v in TYPES.items() if t > 1))
    outcomes = {}
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure pixels compared'] or not states:
            say('Verify    : %s  %d frames: the first board (frame 3595) is not reached; the unit cases and controls need more frames' % (
                os.path.basename(str(r)), c['frames']))
            c, ex, states = verify(patch, r, stop=NEG_FRAMES, collect=2)        # a shorter request still proves the board
            fails.update({k: v for k, v in c.items() if k.endswith('!')})
            if not c['figure pixels compared'] or not states:
                fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')))
        for label, menu, p in patches[1:]:
            uo = unit_tests(p, states[-1:], every=2)
            uf = {k: v for k, v in uo.items() if k.endswith('FAIL!')}
            say('Option    : %s: %d cases -> %s' % (menu, sum(v for k, v in uo.items() if not k.endswith('!') and not k.startswith('  ')),
                                                   'IDENTICAL' if not uf else 'FAILED %s' % str(uf)[:300]))
            fails.update({'%s: %s' % (menu, k): v for k, v in uf.items()})
        for n, p in negative_patches(patch):
            hit = any(k.endswith('FAIL!') for k in unit_tests(_applied(p, z80), states[-1:]))
            outcomes[n] = outcomes.get(n) or hit
        missed = [n for n, hit in outcomes.items() if not hit]
        say('Negative  : %d of %d broken builds caught%s' % (len(outcomes) - len(missed), len(outcomes), '; MISSED %s' % ', '.join(missed) if missed else ''))
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible colour cells checked'], c['visible colour cells holding a figure colour'], 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original 0 (%s)' % (
            VIS_METHOD, c['visible colour cells checked'], c['visible colour cells holding a figure colour'], VIS_ZERO))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d interrupts, %d views, %d figure pixels, %d level builds, %d ends of play -> %s' % (
            os.path.basename(str(r)), c['frames'], c['passes'], c['interrupts'], c['views shown'], c['figure pixels compared'],
            c['level build'], c['end of play'], 'IDENTICAL' if not fails else 'FAILED %s' % str(fails)[:600]))
        say('Pictures  : %s' % ', '.join('%s %d' % (v[1], c['views with: %s' % v[1]]) for v in TYPES.values()))
        say('Cost      : T a pass over the original: the draws %+d, the interrupts with the copy %+d (a pass is 4 or 5 frames of 69888 T)' % (
            c['T a pass over the original: draws'], c['T a pass over the original: interrupts']))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
        ok = ok and all(outcomes.values())
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
