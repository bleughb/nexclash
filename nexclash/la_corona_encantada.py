"""La Corona Encantada (Karoshi Corporation / Relevo Videogames, 2009, 48K) - engine 'la_corona_encantada': the player,
the creatures and the coin as hardware sprites. Facts and design: games/la_corona_encantada.md; hooks:
asm/la_corona_encantada_hooks.asm; the game's places: docs/sites/la_corona_encantada.json (no address stands here).

The game draws up to four masked figures (a plain list) into a back buffer, copies their boxes to the screen and takes
them out again. The build takes the draw's three stores out (the buffer keeps the scenery; R and the registers stay, the time saved
pays for the hooks) and shows the figures as sprites just before each copy, or after it where the beam is on one. Patterns are made
by the build from the game's own graphics: the player's ten pictures and the coin's six are up from the start, a room's
three creatures go up when their type changes (all twelve types are unpacked here with the game's own unpacker). Each
figure is its ink in one fixed colour, black inside its body, and a black outline of one pixel in place of the surround of
the game's mask (figoutline.trim). Two pairs of types are the upper and the lower half of one creature (HALVES): one
colour, one outline round both.

The verifier replays the recording on the ORIGINAL game; at every hook site it runs the original and the patched code
from the same state and compares registers, memory and the composed picture (screen and sprites) with a model built from
the live memory. free_check() runs both whole games side by side from the snapshot with the same keys (the tape's own
state has two routines the recording's lacks) and compares them pass by pass.
"""
import collections
import copy
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable

ENGINE = 'la_corona_encantada'
T = sitetable.load(ENGINE)
S = T.site
RAM = hwaddr.BANK_SIZE
SCREEN, ATTR = hwaddr.SCREEN, hwaddr.ATTR
AREA = S('local.hook.area')
AREA_END = S('local.hook.zeros') + len(T.expected('local.hook.zeros'))
LIST, BUF = S('figure.table'), S('local.back.buffer')
BUF_LEN = 0x1000                # not-address: the buffer's size: lines 0-127
TOBUF = BUF - SCREEN
PLAYER, CREATURES = S('local.player.pictures'), S('local.creature.pictures')
COINS, COINPTR, RECORD = S('local.coin.pictures'), S('local.coin.pointer'), S('local.room.record')
TYPEPTR, TYPETAB, UNPACK = S('local.type.pointers'), S('local.type.table'), S('local.unpacker')
DRAW, PICTURE, BOXES = S('plotter.entry'), S('local.copier.picture'), S('local.copier.boxes')
PASS = S('local.main.pass') + 1
TAKEOUT = S('local.pass.show') + 3
COPY = S('local.copy.return')
ROOMS, NROOMS = S('local.room.table'), 48
SCENE = S('local.scene.player')
FIGS, ROOM, BUILD = S('local.room.figures'), S('local.room.plain'), S('local.room.build')
COIN1 = S('local.coin.draw')
SHOWS = (S('local.pass.show'), S('local.message.show1'), S('local.message.show2'), S('local.message.show3'))
LINE = S('local.plotter.line')  # a line of the draw: its three bytes worked out and stored
# the last byte's LD A,(IY+2) / AND B / OR C, then JR $+2, JP C to the next instruction twice, NOPs: 24 bytes, 18 fetches,
# A and the flags as after the original's, 103 T for 138
QUICK = (b'\xFD\x7E\x02\xA0\xB1\x18\x00\xDA' + (LINE + 10).to_bytes(2, 'little') + b'\xDA' + (LINE + 13).to_bytes(2, 'little') + bytes(11))
SLOW = b''.join(b'\xFD\x7E' + bytes([n, a, o]) + b'\xFD\x7E' + bytes([n]) for n, a, o in ((0, 0xA2, 0xB4), (1, 0xA3, 0xB5), (2, 0xA0, 0xB1)))
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
PAGES, SLOT5, WINDOW = 24, 5, 0xA000    # not-address: first pattern page, the game's page at slot 5, slot 5's address
CODE = PAGES + 4                # not-address: the page with the larger part of the hooks
PAGE8K = 8192                   # not-address
NPLAYER, NTYPES, NPICS, NCOINS = 10, 12, 4, 6
PLINES, CLINES = 24, 16
CLIP = (16, 127)                # not-address: the sprite window's lines
SPRITES = 20
INK, INSIDE, RING = 1, 2, 3     # the pattern values
SITES = dict([(a, ('e_show', 'show')) for a in SHOWS] + [(FIGS, ('e_figs', 'scene')), (ROOM, ('e_room', 'room')),
             (BUILD, ('e_build', 'build')), (COIN1, ('e_coin', 'coin'))])
INTERIORS = tuple(a + k for a in tuple(SITES) + (PICTURE,) for k in (1, 2)) + tuple(LINE + k for k in range(1, 24))
CMP = hooklib.CMP_R             # R too: the game never reads it, but every hook gives it back
INROOM = 0x81                   # not-address: the hooks' v_room: a room (bit 0 clear: none; bits 1, 2: a talking scene's)
COINBIT = 0x10                  # not-address: v_late: the coin waits for the next pass
SCENE_PACE = (0.96, 1.25)       # the owner's minimum; the other end only catches a scene that runs away: without contended memory, as here,
                                # one is 1.16, in the emulators, which have it, all are 0.99 to 1.05 (games/la_corona_encantada.md)
RECORD_NAME = ENGINE

# The sprite colours (RRRGGGBB), one fixed colour a figure type: change them here.
# Dark white for the player; the others are the bright colours the game's own rooms use (its rooms show no dark cyan,
# magenta or yellow anywhere in the recording).
WHITE, BLACK = 0xB6, 0x00
RED, MAGENTA, GREEN, CYAN, YELLOW = 0xE0, 0xE7, 0x1C, 0x1F, 0xFC
FIGURES = ['PLAYER'] + ['CREATURE%d' % n for n in range(NTYPES)] + ['COIN']
NAMES = ['beast', 'snake', 'skull', 'scorpion', 'fish', 'bird', 'spiked ball', 'ghost', 'guardian, upper half', 'guardian, lower half',
         'king, upper half', 'king, lower half']
INKS = dict(zip(FIGURES, [WHITE, RED, GREEN, CYAN, MAGENTA, CYAN, YELLOW, MAGENTA, GREEN, RED, RED, GREEN, GREEN, YELLOW]))
# One tall creature of two types: {upper half: lower half}. halves_of_rooms() reads them from the game's own room table.
HALVES = {'CREATURE8': 'CREATURE9', 'CREATURE10': 'CREATURE11'}
MATE = dict(HALVES, **{b: a for a, b in HALVES.items()})
OUTLINE = BLACK                 # one colour for every figure's outline
PAINTS = [0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0xE0, 0x1C, 0x1F, 0xFC, 0xFF]   # entries 4-15 of every figure, for paint
VISIBLE_METHOD = ('per box copy, the colour cells of the play area under every figure\'s ink: a cell holds a figure colour when '
                  'the build\'s screen after its copy holds figure pixels there; the composed picture (screen and sprites) is '
                  'compared with the original\'s screen')


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_la_corona_encantada(snap):
    try:
        return T.accepts(snap)
    except Exception:           # noqa: BLE001 - any other snapshot kind is not this game
        return False


def _w(get, a):
    return get(a) | get(a + 1) << 8


# ---- the pictures ---------------------------------------------------------------------------------------------------

def masked(rows):
    """Lines of mask, graphic, mask, graphic -> (ink pixels, pixels the mask clears)."""
    ink, clear = set(), set()
    for y in range(len(rows) // 4):
        m, g = rows[4 * y] << 8 | rows[4 * y + 2], rows[4 * y + 1] << 8 | rows[4 * y + 3]
        for x in range(16):
            if g >> (15 - x) & 1:
                ink.add((x, y))
            if not m >> (15 - x) & 1:
                clear.add((x, y))
    return ink, clear


def coin_ink(rows):
    return {(x, y) for y in range(16) for x in range(16) if (rows[2 * y] << 8 | rows[2 * y + 1]) >> (15 - x) & 1}


def filled(ink, n=16):
    """A plain graphic's body: everything the scenery cannot reach from outside (the coin is solid)."""
    out, todo = set(), [(-1, -1)]
    while todo:
        p = todo.pop()
        if p in out or p in ink or not (-1 <= p[0] <= n and -1 <= p[1] <= n):
            continue
        out.add(p)
        todo += [(p[0] + dx, p[1] + dy) for dx, dy in figoutline.NEAR4]
    return {(x, y) for x in range(n) for y in range(n)} - out


def values(ink, clear, outline=True):
    """{(x, y): INK | INSIDE | RING} of a masked figure: solid inside its body, the mask's surround taken off, a 1-pixel
    outline (up, down, left, right) in its place."""
    body, ring = figoutline.trim(ink, clear)
    v = {p: INSIDE for p in body}
    v.update({p: INK for p in ink})
    if outline:
        v.update({p: RING for p in ring if p not in v})
    return v


def unpack(mem, n):
    """The 256 bytes of creature type n, by the game's own unpacker in the simulator."""
    from skoolkit.simulator import Simulator
    m = list(mem)
    top = 0xFFF0                # not-address: the unpacker's stack in this run
    m[top] = m[top + 1] = 0
    sim = Simulator(m, {'SP': top, 'PC': UNPACK, 'HL': _w(m.__getitem__, TYPETAB + 2 * n), 'DE': CREATURES})
    sim.run(UNPACK, 0)
    return bytes(sim.memory[CREATURES:CREATURES + 256])


def halves_of_rooms(mem):
    """[(upper type, lower type, room)] of the creatures a room's table joins: the same way, ends, speed and start, 16
    pixels apart across it - read from the game, so a pair the colours above forget is found."""
    out = []
    for n in range(NROOMS):
        r = [bytes(mem[ROOMS + 33 * n + 11 * k:ROOMS + 33 * n + 11 * k + 11]) for k in range(3)]
        for a in r:
            for b in r:
                if b[3] - a[3] == 16 and all(a[i] == b[i] for i in (0, 1, 2, 4, 9)):
                    out.append((a[5], b[5], n))
    return out


def half(name, raw, mate, outline=True):
    """Pattern values of one half of a tall creature: the outline goes round both halves, none across the join."""
    up = name in HALVES
    ink, clear = masked(raw + mate if up else mate + raw)
    v = values(ink, clear, outline)
    return {(x, y - (0 if up else CLINES)): n for (x, y), n in v.items() if (y < CLINES) == up}


class Art:
    """Every picture of the game from its own memory: raw bytes and pattern values, keyed (figure name, picture)."""

    def __init__(self, mem, outline=True):
        self.raw, self.val = {}, {}
        for n in range(NPLAYER):
            a = PLAYER + 4 * PLINES * n
            self.raw['PLAYER', n] = bytes(mem[a:a + 4 * PLINES])
        for t in range(NTYPES):
            b = unpack(mem, t)
            for n in range(NPICS):
                self.raw['CREATURE%d' % t, n] = b[4 * CLINES * n:4 * CLINES * (n + 1)]
        for n in range(NCOINS):
            a = COINS + 48 * n
            self.raw['COIN', n] = bytes(mem[a:a + 32])
        for a, b, room in halves_of_rooms(mem):
            if HALVES.get('CREATURE%d' % a) != 'CREATURE%d' % b:
                raise ValueError('room %d joins creature types %d and %d: not in HALVES' % (room, a, b))
        for k, b in self.raw.items():
            self.val[k] = picture(k[0], b, outline, self.mate(*k))

    def mate(self, name, n):
        return self.raw[MATE[name], n] if name in MATE else None


def picture(name, raw, outline=True, mate=None):
    if mate is not None:
        return half(name, raw, mate, outline)
    if name == 'COIN':
        ink = coin_ink(raw)
        body = filled(ink)
        v = {p: INK if p in ink else INSIDE for p in body}
        if outline:
            v.update({p: RING for p in figoutline.outline(body)})
        return v
    return values(*masked(raw), outline=outline)


def key(name, pic, row, byte):
    return '%s:%d:%d,%d' % (name, pic, row, byte)


def pattern(name, pic, v, cmap=None):
    """Pattern values -> 512 bytes: 2 x 2 4-bit 16 x 16 patterns; the picture's pixel (0, 0) is at (1, 1). cmap: a colour
    map (docs/COLOURS.md): key NAME:picture:line,byte of the 32 x 32 field, 8 values (0: as made), 4th item: a mask of
    pixels painted see-through."""
    f = [[v.get((x - 1, y - 1), 0) for x in range(32)] for y in range(32)]
    if cmap:
        for y in range(32):
            for b in range(4):
                e = cmap.get(key(name, pic, y, b))
                if not e or e[0] != check(f[y][8 * b:8 * b + 8]):
                    continue
                for k in range(8):
                    n = int(e[2][k], 16) if isinstance(e[2], str) else e[2][k]
                    if len(e) > 3 and e[3] >> (7 - k) & 1:
                        f[y][8 * b + k] = 0
                    elif n:
                        f[y][8 * b + k] = n
    out = bytearray()
    for ty in (0, 16):
        for tx in (0, 16):
            for y in range(16):
                r = f[ty + y][tx:tx + 16]
                out += bytes(r[i] << 4 | r[i + 1] for i in range(0, 16, 2))
    return bytes(out)


def check(vals):
    """The check byte of a colour map entry: the made values of its 8 pixels, folded."""
    n = 0
    for v in vals:
        n = (n * 5 + v) & 255
    return n


def make_pages(art, cmap=None):
    """{8K page: patterns}: the player and the coin (start-up), then four creature types a page."""
    def fig(name, n):
        return b''.join(pattern(name, k, art.val[name, k], cmap) for k in range(n))
    out = {PAGES: fig('PLAYER', NPLAYER) + fig('COIN', NCOINS)}
    for p in range(NTYPES // 4):
        out[PAGES + 1 + p] = b''.join(fig('CREATURE%d' % (4 * p + t), NPICS) for t in range(4))
    if any(len(b) != PAGE8K for b in out.values()):
        raise ValueError('pattern pages do not fill 8K')
    return out


def palette(inks=None, outline=OUTLINE):
    """The 14 x 16 sprite palette entries: a figure type's ink, the black inside it, the outline, the paint colours."""
    out = bytearray()
    for name in FIGURES:
        out += bytes([0, (inks or INKS)[name], BLACK, outline]) + bytes(PAINTS)
    return bytes(out)


# ---- the build ------------------------------------------------------------------------------------------------------

class Patch:
    name = 'La Corona Encantada: player, creatures and coin -> hardware sprites (hooks in RAM and bank 14, patterns in banks 12-13)'

    def __init__(self, prof=None, outline=True, cmap=None, inks=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.area = bytes.fromhex(h['area'])
        if AREA + len(self.area) > AREA_END:
            raise ValueError('hooks longer than their area')
        setup = bytearray(bytes.fromhex(h['setup']))
        o = self.syms['colours'] - SETUP_ORG
        self.palette = palette(inks)
        setup[o:o + len(self.palette)] = self.palette
        self.stub_extra, self.setup_call = bytes(setup), SETUP_ORG
        self.page = bytes.fromhex(h['page'])
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True         # the game keeps its copy of port 0x7FFD there
        self.outline, self.cmap = outline, cmap
        self.sites = [(AREA, None, self.area), (PICTURE, None, self._op(0xC3, 'e_hide'))]
        self.sites += [(a, None, self._op(0xC3 if a == COIN1 else 0xCD, sym)) for a, (sym, kind) in SITES.items()]
        self.sites += [(LINE, None, QUICK)]
        self.pages, self.extra_banks = None, {}

    def _op(self, op, sym):
        return bytes([op]) + self.syms[sym].to_bytes(2, 'little')

    def set_art(self, mem):
        self.art = Art(mem, self.outline)
        self.pages = make_pages(self.art, self.cmap)
        self.pages[CODE] = self.page + bytes(PAGE8K - len(self.page))
        self.extra_banks = {PAGES // 2 + i: self.pages[PAGES + 2 * i] + self.pages[PAGES + 2 * i + 1] for i in range(2)}
        self.extra_banks[CODE // 2] = self.pages[CODE] + bytes(PAGE8K)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('La Corona Encantada patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        mem = bytes(RAM) + bytes(ram)

        class View:
            machine, memory = '48K', mem
        bad = T.check(View)
        if bad:
            raise ValueError('not the La Corona Encantada dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(mem)
        self.sites = [(a, mem[a:a + len(new)], new) for a, old, new in self.sites]
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * RAM:(k + 1) * RAM]) for k in range(3))


def _convert(z80, path, say, label, patch=None):
    from . import z80tonex as zt
    from .nextboot import check as boot
    conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    span = (conv[1], conv[1] + len(conv[2]))
    bad = boot(path, z80, patch, span) + boot(path, z80, patch, span, nexload=True)
    say('%-10s: %s  %s  boot %s (start-up tail 0x%04X)' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                                          'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200], conv[1]))
    return not bad


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return coloursheet.load(p) if os.path.exists(p) else {}


def build(z80, out, name, say=print):
    """The plain and the sprite build with their boot checks. -> (ok, patch)"""
    cmap = colour_map()
    patch = Patch(cmap=cmap)
    ok = _convert(z80, os.path.join(out, name + '.nex'), say, 'Plain')
    ok = _convert(z80, os.path.join(out, name + '_sprites.nex'), say, 'Sprites', patch) and ok
    return ok, patch


# ---- paint (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) -----------------------------------------------------------------

COLOURS = 'docs/profiles/la_corona_encantada_colours.json'      # a painted colour map; none yet: the colours above
RECOLOUR = {'game': RECORD_NAME, 'output': 'sprites', 'colours': COLOURS, 'clear': True, 'figures': FIGURES,
            'roles': dict(banks=(PAGES // 2, PAGES // 2 + 1), body=INK, inside=INSIDE, outline=RING),
            'note': 'key = FIGURE:picture:line,byte of its 32 x 32 field (the picture at 1,1); value 1 ink, 2 black inside, '
                    '3 outline, 4-15 the paint colours; check = the made values of the 8 pixels'}
scenery_map = scenerypaint.ula_map


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: the player, the packed creatures and the coin."""
    first, last = _w(peek, TYPETAB), _w(peek, TYPETAB + 2 * NTYPES - 2) + 256
    data = bytes(peek(a) for r in ((PLAYER, PLAYER + 4 * PLINES * NPLAYER), (COINS, COINS + 48 * NCOINS), (first, last)) for a in range(*r))
    return {'schema': 1, 'game': RECORD_NAME, 'engine': ENGINE, 'keys': 'corona-1: FIGURE:picture:line,byte',
            'inputs': hashlib.md5(data).hexdigest(), 'geometry': None}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint), laid out as make_pages() lays them: 2 x 2 each."""
    out, at = {}, 0
    for name, n in [('PLAYER', NPLAYER), ('COIN', NCOINS)] + [('CREATURE%d' % t, NPICS) for t in range(NTYPES)]:
        for k in range(n):
            out['%s:%d' % (name, k)] = (2, list(range(at, at + 4)))
            at += 4
    return out


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the pattern banks made again; anything else is refused."""
    from .recolour import banks, nex_peek, splice
    have, peek = banks(nex), nex_peek(nex)
    p = Patch()
    if not {PAGES // 2, PAGES // 2 + 1} <= set(have) or bytes(peek(AREA + i) for i in range(len(p.area) - 8)) != p.area[:-8]:
        raise ValueError('not a La Corona Encantada sprite build of this version')
    now = have[PAGES // 2] + have[PAGES // 2 + 1]
    p.outline = any(b >> 4 == RING or b & 15 == RING for b in now)
    p.cmap = cmap
    p.set_art([peek(a) for a in range(65536)])
    out, changed = splice(nex, p.extra_banks)
    return out, {'banks changed': changed, 'map entries': len(cmap)}


# ---- machines for one hook event --------------------------------------------------------------------------------------

LIMIT = 3000000                 # not-address: instructions of one hooked call
SLACK = 64                      # not-address: bytes below the final stack a call may leave different


class _O:
    """The original: an overlay over a memory; writes below 0x4000 are dropped, as the ROM does."""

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
    """The patched build: its sites, its own hook area (kept from event to event), the pattern pages at slot 5."""

    def __init__(s, get, rig):
        _O.__init__(s, get)
        s.rig = rig

    def __getitem__(s, a):
        if WINDOW <= a < WINDOW + PAGE8K:
            pg = s.rig.nm.nr.get(hwaddr.NR_MMU0 + 5, SLOT5)
            if pg == CODE:
                return s.rig.page[a - WINDOW]
            if pg != SLOT5:
                return s.rig.patch.pages[pg][a - WINDOW]
        if AREA <= a < AREA_END:
            return s.rig.area[a - AREA]
        v = s.ov.get(a)
        if v is not None:
            return v
        v = s.rig.psite.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        pg = s.rig.nm.nr.get(hwaddr.NR_MMU0 + 5, SLOT5) if WINDOW <= a < WINDOW + PAGE8K else SLOT5
        if pg == CODE and a < s.rig.vars:
            s.rig.page[a - WINDOW] = v
        elif pg != SLOT5:
            s.rig.fault = 'a write at %04X while a pattern page is at slot 5' % a
        elif AREA <= a < AREA_END:
            s.rig.area[a - AREA] = v
        else:
            _O.__setitem__(s, a, v)


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


class _Next(hooklib.NextModel):
    """hooklib.NextModel with the first sprite palette and the clip window's four values."""

    def __init__(self, *a, **k):
        self.pal, self.pal_i, self.clip = {}, 0, []
        hooklib.NextModel.__init__(self, *a, **k)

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


def _bind(nm, sim):
    from .z80n import install
    nm.real = nm.now()
    nm.sim, nm.R, nm.t_last = sim, sim.registers, sim.registers[25]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


def _run(sim, stop, at=None, watch=None):
    """Run to stop (a set); at = (nth instruction, callback) for the interrupt tests; watch = (address, callback): called
    each time it is reached. -> returned"""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] not in stop or (at and n == 0):
        if at and n == at[0]:
            at[1](sim)
        if watch and R[24] == watch[0] and mem[R[24]] == 0xED:
            if R[2] | R[3] and not getattr(sim, 'in_ldir', False):
                watch[1](sim)
            sim.in_ldir = (R[2] << 8 | R[3]) > 1
        ops[mem[R[24]]]()
        n += 1
        if n > LIMIT:
            return False
    return True


class Rig:
    """The patched side of a verify run: the hook area and the Next persist from event to event."""

    def __init__(self, patch):
        from skoolkit.simulator import Simulator
        from .sk import rw_simulator
        if patch.pages is None:
            raise ValueError('the patch has no pictures: build (apply) it first')
        self.patch, self.RW, self.fault = patch, rw_simulator(), None
        self.area = bytearray(patch.area) + bytearray(AREA_END - AREA - len(patch.area))
        self.psite = {a + k: b for a, old, new in patch.sites if not AREA <= a < AREA_END for k, b in enumerate(new)}
        self.nm = _Next(Simulator(bytearray(65536), {}), speed=0)
        self.nm.nr[hwaddr.NR_MMU0 + 5] = SLOT5
        self.v_room = patch.syms['v_room'] - AREA
        self.page, self.vars = bytearray(patch.pages[CODE]), patch.syms['p_show']           # its variables stand before its code
        self.v_types, self.v_late, self.v_y = (patch.syms[n] - WINDOW for n in ('v_types', 'v_late', 'v_y'))
        m = bytearray(65536)
        m[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
        ok, p, sim = self.run(m.__getitem__, [0] * 12 + [0xFFF0] + [0] * 17, SETUP_ORG, {0})     # not-address: the set-up run's own stack
        self.ok = ok

    def run(self, get, regs, pc, stop, speed=None, at=None):
        from . import simpool
        p = _P(get, self)
        sim = simpool.machine(self.RW, p, list(regs), slot='p')
        if speed is not None:
            self.nm.nr[7] = speed
        _bind(self.nm, sim)
        sim.registers[24] = pc
        t0 = self.nm.now()
        ok = _run(sim, stop, at)
        self.last_t = self.nm.now() - t0
        return ok, p, sim


def _orig(get, regs, pc, stop, at=None):
    from skoolkit.simulator import Simulator
    from . import simpool
    o = _O(get)
    sim = simpool.machine(Simulator, o, list(regs), slot='o')
    sim.set_tracer(_NoPorts())
    sim.registers[24] = pc
    return _run(sim, stop, at), o, sim


# ---- the model: what must be on the screen ------------------------------------------------------------------------------

def figure_of(get, k):
    """List record k -> None (nothing shown) or (figure name, picture, x, y, raw bytes, colour group)."""
    r = LIST + 16 * k
    y, x, g, lines = get(r), get(r + 1), _w(get, r + 2), get(r + 4)
    if y == 255:
        return None
    if CREATURES <= g < CREATURES + 0x300:      # not-address: three creatures of 256 bytes
        c, pic = divmod(g - CREATURES, 256)
        name, pic, size = 'CREATURE%d' % ((_w(get, TYPEPTR + 2 * c) - TYPETAB) // 2), pic // (4 * CLINES), 4 * CLINES
    else:
        pic, rest = divmod(g - PLAYER, 4 * PLINES)
        name, size = ('PLAYER' if not rest and 0 <= pic < NPLAYER else None), 4 * PLINES
    return name, pic, x, y, bytes(get(g + i) for i in range(size)), lines


def coin_at(get):
    """The room's coin: None or (x, y, first screen address, second)."""
    r = _w(get, RECORD)
    a, b = _w(get, r + 1), _w(get, r + 3)
    if get(r) != 1 or not a >> 8:
        return None
    return (a & 31) * 8, (a >> 5 & 0xC0) | (a >> 2 & 0x38), a, b


def model(get, figures, outline=True, art=None):
    """-> ({(x, y): (figure name, value)} of the sprite layer inside the window, [faults])."""
    out, bad = {}, []

    def put(name, v, x0, y0):
        for (x, y), n in v.items():
            if 0 <= x0 + x < 256 and CLIP[0] <= y0 + y <= CLIP[1]:
                out[x0 + x, y0 + y] = (name, n)
    c = coin_at(get)
    if c:
        a = _w(get, COINPTR)
        put('COIN', picture('COIN', bytes(get(a + i) for i in range(32)), outline), c[0], c[1])
    for k in range(4) if figures else ():
        f = figure_of(get, k)
        if f:
            if f[0] is None or f[5] * 4 != len(f[4]):
                bad.append('list record %d holds a graphic the build does not know' % k)
            else:
                put(f[0], picture(f[0], f[4], outline, art.mate(f[0], f[1]) if art else None), f[2], f[3])
    return out, bad


def layer(nm):
    """The sprite layer the Next shows: {(x, y): (sprite palette index)}, the clip window applied, index 0 see-through."""
    out = {}
    x0, x1, y0, y1 = (nm.clip + [0, 255, 0, 191])[:4] if len(nm.clip) == 4 else (0, 255, 0, 191)
    order = list(nm.attrs) if not nm.nr.get(0x15, 0) & 0x40 else list(reversed(nm.attrs))
    if not nm.nr.get(0x15, 0) & 1:
        return out
    for a in order:
        if not a[3] & 0x80:
            continue
        x, y = (a[0] | (a[2] & 1) << 8) - 32, (a[1] | (a[4] & 1) << 8) - 32
        n = ((a[3] & 63) << 1 | a[4] >> 6 & 1) * 128
        for r in range(16):
            for c in range(16):
                b = nm.pattern[n + 8 * r + c // 2]
                v = b & 15 if c & 1 else b >> 4
                if v != nm.nr.get(0x4B, 0xE3) & 15 and x0 <= x + c <= x1 and y0 <= y + r <= y1:
                    out[x + c, y + r] = (a[2] & 0xF0) + v
    return out


def _bit(get, x, y):
    return get(SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3) >> (7 - (x & 7)) & 1


def coin_cells(get):
    """Screen addresses of the coin's 32 bytes (none: no coin)."""
    c = coin_at(get)
    return {h + 256 * r + b for h in c[2:] for r in range(8) for b in (0, 1)} if c else set()


def clean_buffer(get, R):
    """The buffer without the figures (the game's own take-out, run on a copy)."""
    r = list(R)
    r[12] = (r[12] - 2) & 0xFFFF
    o = _O(get)
    from skoolkit.simulator import Simulator
    from . import simpool
    sim = simpool.machine(Simulator, o, r, slot='c')
    sim.set_tracer(_NoPorts())
    sim.registers[24] = TAKEOUT
    _run(sim, {TAKEOUT + 3})
    return {a: v for a, v in o.ov.items() if BUF <= a < BUF + BUF_LEN}


# ---- one event -------------------------------------------------------------------------------------------------------------

def kind_of(pc, get, R):
    """The event at pc: (kind, return address) or None (part of an event already compared)."""
    if pc == DRAW:
        return 'draw', _w(get, R[12])
    if pc == PICTURE:
        back = _w(get, R[12])
        return None if back in (FIGS + 3, ROOM + 3) else ('picture', back)
    if pc == COIN1:
        return 'coin', _w(get, R[12])
    return SITES[pc][1], pc + 3


def label(kind, get):
    """The kind a captured state is kept under: a room and its build with a coin apart from those without."""
    return kind + ' with a coin' if kind in ('room', 'build') and coin_at(get) else kind


def event(rig, pc, get, R, c, speed=None, at=None):
    """The original and the patched code from the same state, compared. -> [faults]"""
    k = kind_of(pc, get, R)
    if k is None:
        return []
    kind, stop = k
    room = bool(rig.area[rig.v_room] & 1)
    waits = rig.page[rig.v_late] & COINBIT
    ok1, o, so = _orig(get, R, pc, {stop}, at and (0, at[1]))
    # the build's own view: its buffer never holds a figure, nor in a room the coin
    view = {}
    if kind in ('show', 'scene'):
        view.update(clean_buffer(get, R))
    cells = coin_cells(get) if kind in ('show', 'scene', 'room') or room else set()
    if kind != 'build':
        view.update({a + TOBUF: 0 for a in cells})
    pget = (lambda a: view[a] if a in view else get(a)) if view else get
    ok2, p, sp = rig.run(pget, R, pc, {stop}, speed, at)
    fl = []
    if not ok1 or not ok2:
        return ['%s: no return (%s %s)' % (kind, ok1, ok2)]
    fl += ['%s: register %d %02X/%02X' % (kind, i, so.registers[i], sp.registers[i]) for i in CMP if so.registers[i] != sp.registers[i] and
           not (i in (hooklib.F, hooklib.D, hooklib.E) and kind == 'coin') and not (at and i == hooklib.R)]
    # (after the coin the flags and DE are dead: the code it returns to loads its own registers before it reads them. With an interrupt inside a hook R loses the handler's count.)
    if rig.fault:
        fl.append('%s: %s' % (kind, rig.fault))
        rig.fault = None
    if speed is not None and rig.nm.nr[7] & 3 != speed:
        fl.append('%s: the speed is not given back' % kind)
    if rig.nm.nr.get(hwaddr.NR_MMU0 + 5) != SLOT5:
        fl.append('%s: slot 5 is not given back' % kind)
    top = so.registers[12]
    if kind == 'build':
        cells = coin_cells(get)
    for a in sorted(set(o.ov) | set(p.ov)):
        want = o[a]
        if kind == 'draw' and BUF <= a < BUF + BUF_LEN:
            want = pget(a)
        elif kind == 'build' and a - TOBUF in cells:
            want = 0
        elif kind in ('show', 'scene', 'room', 'picture') and SCREEN <= a < SCREEN + BUF_LEN and a in o.ov:
            want = pget(a + TOBUF)
        elif kind == 'coin' and room and a in cells:
            want = get(a)
        if p[a] != want and not 0 < (top - a) & 0xFFFF <= SLACK:
            fl.append('%s: memory %04X %02X/%02X' % (kind, a, want, p[a]))
            if len(fl) > 8:
                break
    if rig.nm.c.get('upload into a shown pattern!'):
        c['pattern bytes sent while a sprite showed the pattern'] += rig.nm.c.pop('upload into a shown pattern!')
    c['%ss' % kind] += 1
    c['T %s' % kind] += int(rig.last_t - (so.registers[25] - R[25]))
    c['worst T %s' % kind] = max(c['worst T %s' % kind], int(rig.last_t - (so.registers[25] - R[25])))
    if kind == 'draw':
        drawn(get, o, c, fl)
    if kind in ('show', 'scene', 'room', 'picture', 'coin'):
        fl += look(rig, kind, get, o, p, c, room, waits)
    return fl


def drawn(get, o, c, fl):
    """The model's figures against the original's own draw: every figure pixel no later figure covers is set in the buffer."""
    top = {}
    for k in range(4):
        f = figure_of(get, k)
        if f and f[0]:
            ink, clear = masked(f[4])
            for x, y in ink | clear:
                if f[3] + y >= CLIP[0] and f[2] + x < 256:
                    top[f[2] + x, f[3] + y] = (x, y) in ink
    for (x, y), v in top.items():
        c['drawn pixels against the original'] += 1
        if _bit(lambda a: o[a + TOBUF], x, y) != v:
            fl.append('draw: the original\'s pixel %d,%d is not the model\'s' % (x, y))
            break


def look(rig, kind, get, o, p, c, room, waits=0):
    """The composed picture after an event: the sprite layer against the model, and screen + sprites against the original's."""
    fl = []
    have = layer(rig.nm)
    if kind == 'picture':
        if have:
            fl.append('picture: %d sprite pixels left over a picture that is no room' % len(have))
        return fl
    if kind == 'coin':
        if not room:
            return ['coin: a sprite outside a room'] if have else []
        if rig.page[rig.v_late] & COINBIT:
            c['coin pictures left for the next pass (the beam was on the coin)'] += 1
            return fl
        have = {q: v for q, v in have.items() if v >> 4 == 13}
    if kind in ('show', 'scene') and rig.page[rig.v_late] & 0x7F:
        fl.append('%s: figures still waiting for the beam after the copy (%02X)' % (kind, rig.page[rig.v_late]))
    want, bad = model(get, kind in ('show', 'scene'), rig.patch.outline, rig.patch.art)
    fl += ['%s: %s' % (kind, b) for b in bad]
    want = {q: v for q, v in want.items() if kind != 'coin' or v[0] == 'COIN'}
    if kind == 'show' and not waits:            # the coin shows the picture of its last change, checked at the coin event
        old = {q for q, v in want.items() if v[0] == 'COIN'} | {q for q, v in have.items() if v >> 4 == 13}
        want, have = ({q: v for q, v in d.items() if q not in old} for d in (want, have))
    wanted = {q: 16 * FIGURES.index(n) + v for q, (n, v) in want.items()}
    if kind == 'coin':                          # figures may stand over it
        wanted = {q: v for q, v in wanted.items() if q in have}
    if have != wanted:
        d = [q for q in set(have) | set(wanted) if have.get(q) != wanted.get(q)]
        fl.append('%s: %d sprite pixels differ from the model (first %s: %s, model %s)' % (kind, len(d), d[0], have.get(d[0]), wanted.get(d[0])))
    c['sprite pixels compared'] += len(wanted)
    for q, i in have.items():
        if i & 15 in (INK, INSIDE, RING) and rig.nm.pal.get(i) != WANT_PAL[i]:
            fl.append('%s: palette entry %d is %s, not %02X' % (kind, i, rig.nm.pal.get(i), WANT_PAL[i]))
            break
    if kind != 'show':
        return fl
    # the picture: a figure's ink where the original has it, the scenery everywhere no figure (nor its mask) is
    masks, ink, coin = {}, set(), set()
    cz = coin_at(get)
    if cz:
        coin = {(cz[0] + x, cz[1] + y) for x in range(-1, 17) for y in range(-1, 17)}
    for k in range(4):
        f = figure_of(get, k)
        if f and f[0]:
            i, m = masked(f[4])
            for x, y in i | m:
                masks[f[2] + x, f[3] + y] = (x, y) in i
    ink = {q for q, v in masks.items() if v and q[0] < 256 and CLIP[0] <= q[1] <= CLIP[1]}
    og, pg = o.__getitem__, p.__getitem__
    lost = [q for q in ink if q not in coin and not (_bit(og, *q) and have.get(q, 0) & 15 == INK)]
    under = [q for q in lost if _bit(og, *q) and have.get(q, 0) & 15 == RING]      # under the outline of the figure in front
    c['ink pixels of a back figure under a front figure\'s outline'] += len(under)
    lost = sorted(set(lost) - set(under))
    if lost:
        fl.append('show: %d ink pixels of the original\'s figures are not shown (first %s)' % (len(lost), lost[0]))
    c['figure ink pixels against the original\'s screen'] += len(ink)
    cells = {(x >> 3, y >> 3) for x, y in ink}
    c['visible cells checked'] += len(cells)
    c['visible cells original'] += len({(x >> 3, y >> 3) for x, y in ink if _bit(og, x, y)})
    c['visible cells figure'] += len({(x >> 3, y >> 3) for x, y in ink if _bit(pg, x, y) and not _bit(lambda a: p[a + TOBUF], x, y)})
    c['shows with the player'] += figure_of(get, 0) is not None
    return fl


WANT_PAL = palette()


def verify(patch, rzx_path, stop=None, collect=0, progress=None, only=None, abort=False):
    """Replay the RZX on the original; at every site the original and the patched code from the same state.
    -> (Counter, examples, states)"""
    from . import rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
    rig, st = Rig(patch), {'frame': 0}

    class Stop(Exception):
        pass

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 500 == 0:
            progress(st['frame'])

    def on_pc(pc, sim):
        m, R = sim.memory, list(sim.registers)
        k = kind_of(pc, m.__getitem__, R)
        if k is None:
            return
        lab = label(k[0], m.__getitem__)
        if collect and len(states[lab]) < collect and (len(states[lab]) < collect // 2 or st['frame'] % 7 == 0):
            states[lab].append((pc, R, bytes(m[0:65536]), bytes(rig.area)))
        for f in event(rig, pc, m.__getitem__, R, c):
            key_ = f.split(':')[0] + ' mismatch!'
            c[key_] += 1
            if len(ex[key_]) < 5:
                ex[key_].append((st['frame'], hex(pc), f))
            if abort:
                raise Stop
    try:
        n, err = rzx.trace(rzx_path, set(SITES) | {DRAW, PICTURE}, on_pc, stop=stop, on_frame_end=on_frame_end)
        if err:
            c['replay desynchronised!'] += 1
            ex['replay desynchronised!'].append(str(err)[:80])
    except Stop:
        n = st['frame']
    c['frames'] = n
    return c, ex, states


KINDS = ('draw', 'show', 'scene', 'room', 'room with a coin', 'build', 'build with a coin', 'coin', 'picture')


def seek_states(patch, rzx_path, kinds, n=3):
    """States of event kinds a short window does not reach, from the first calls in the recording (the original only; the
    replay ends once every kind has n). The hook area of each: the room flag as the hooks would have it."""
    from . import rzx
    states, st = collections.defaultdict(list), {'room': 0}
    v_room = patch.syms['v_room'] - AREA

    class Stop(Exception):
        pass

    def on_pc(pc, sim):
        m, R = sim.memory, list(sim.registers)
        k = kind_of(pc, m.__getitem__, R)
        if k is None:
            return
        lab = label(k[0], m.__getitem__)
        if lab in kinds and len(states[lab]) < n and (k[0] != 'coin' or st['room']):
            area = bytearray(patch.area) + bytearray(AREA_END - AREA - len(patch.area))
            area[v_room] = INROOM if st['room'] else INROOM - 1
            states[lab].append((pc, R, bytes(m[0:65536]), bytes(area)))
            if all(len(states[q]) >= n for q in kinds):
                raise Stop
        if k[0] in ('scene', 'room', 'picture'):
            st['room'] = int(k[0] != 'picture')
    try:
        rzx.trace(rzx_path, set(SITES) | {DRAW, PICTURE}, on_pc)
    except Stop:
        pass
    return states


# ---- unit cases ----------------------------------------------------------------------------------------------------------------

def _varied(kind, get):
    """Memories made from a captured one, with what the recording may not hold: every creature type and player picture,
    figures over each other in both orders, at the screen's edges, none at all."""
    base = [get(a) for a in range(65536)]

    def with_(types, figs):
        m = list(base)
        rec = _w(m.__getitem__, S('local.room.record'))
        for k, t in enumerate(types):
            b = unpack(base, t)
            m[CREATURES + 256 * k:CREATURES + 256 * (k + 1)] = list(b)
            p = TYPETAB + 2 * t
            m[TYPEPTR + 2 * k], m[TYPEPTR + 2 * k + 1] = p & 255, p >> 8
        for k, f in enumerate(figs):
            r = LIST + 16 * k
            if f is None:
                m[r] = 255
                continue
            x, y, pic = f
            g = PLAYER + 96 * pic if k == 0 else CREATURES + 256 * (k - 1) + 64 * (pic % 4)     # not-address: picture sizes
            m[r], m[r + 1], m[r + 2], m[r + 3] = y, x, g & 255, g >> 8
        return m, rec
    yield 'types 0-2, one over the other', with_((0, 1, 2), [(100, 40, 0), (104, 44, 1), (108, 50, 2), (96, 52, 3)])[0]
    yield 'types 3-5, the edges', with_((3, 4, 5), [(8, 0, 5), (232, 104, 0), (0, 104, 1), (239, 20, 2)])[0]
    yield 'types 6-8', with_((6, 7, 8), [(80, 104, 9), (82, 100, 3), (60, 24, 0), (61, 25, 1)])[0]
    yield 'types 9-11, no player', with_((9, 10, 11), [None, (30, 30, 2), (47, 30, 3), (64, 30, 0)])[0]
    yield 'no figure', with_((0, 0, 0), [None] * 4)[0]


def _shown_junk(rig):
    """Every one of the hooks' sprites shown somewhere, as an earlier room left them."""
    for n in range(SPRITES):
        rig.nm.attrs[n] = [40 + 4 * n, 60 + 20 * (n // 4), 0xD0 if n < 4 else 0x10, 0xC0, 0x80]
    rig.page[rig.v_y:rig.v_y + 5] = bytes(29 + 20 * k | 1 for k in range(5))
    rig.nm._shown = None


def unit_tests(patch, states, neg=None):
    """Captured events at every speed from every sprite shown; the made-up figure lists; an interrupt inside the hooks.
    neg: a broken build: its first caught case ends the run."""
    u = collections.Counter()

    class Caught(Exception):
        pass

    def go(name, pc, R, get, area, speed=None, at=None, prepare=None):
        rig = Rig(patch)
        rig.area[rig.v_room] = area[rig.v_room]         # the state a real run would have there, but no creature is up yet
        _shown_junk(rig)
        if prepare:
            prepare(rig)
        if kind_of(pc, get, R)[0] == 'coin' and not rig.area[rig.v_room] & 1:
            rig.nm.attrs[:] = [[0] * 5 for _ in range(128)]
            rig.page[rig.v_y:rig.v_y + 5] = b'\xFF' * 5
        fl = event(rig, pc, get, R, collections.Counter(), speed, at)
        u['%s %s' % (name, 'ok' if not fl else 'FAIL!')] += 1
        for f in fl[:1]:
            u['detail: %s: %s' % (name, f)] += 1
            if neg:
                raise Caught
    def cases():
        for kind, lst in sorted(states.items()):
            for pc, R, mem, area in lst[:4]:
                for speed in hooklib.CLOCKS:
                    go('%s, speed %d' % (kind, speed), pc, R, mem.__getitem__, area, speed)
        for pc, R, mem, area in states.get('draw', [])[:1]:
            for made, m in _varied('show', mem.__getitem__):
                go('draw, %s' % made, pc, R, m.__getitem__, area)
                # the draw and the save before it run on the original, then the copy is the event
                o = _O(m.__getitem__)
                show = SHOWS[0]
                r = list(R)
                r[12] = (r[12] + 2) & 0xFFFF
                ok, o, so = _orig(m.__getitem__, r, show - 6, {show})
                m2 = [o[a] for a in range(65536)]
                go('show, %s' % made, show, list(so.registers), m2.__getitem__, area)
                for nth in (3, 40, 400, 3000, 9000):
                    go('interrupt in show, %s' % made, show, list(so.registers), m2.__getitem__, area, at=(nth, _interrupt))
    try:
        for name, fl in (('one creature of two halves', halves_check(patch)),) + tuple(
                (n, f(patch, states)[1]) for n, f in (('leaving with the copy', leaving_check),
                                                      ('the beam', lambda p, s: beam_check(p, s, 12 if neg else 4)))):
            u['%s %s' % (name, 'ok' if not fl else 'FAIL!')] += 1
            for f in fl[:1]:
                u['detail: %s: %s' % (name, f)] += 1
                if neg:
                    raise Caught
        cases()
    except Caught:
        pass
    return u


def halves_check(patch):
    """The two halves of every tall creature as the Next shows them, put together 16 lines apart, against the creature drawn
    in one piece: one colour, one outline round it, nothing across the join. From the patterns and the palette of the build
    (patch.pages, patch.palette), not from the code that makes them. -> [faults]"""
    fl = []

    def shown(name, n):
        t = int(name[8:])
        o = 512 * (NPICS * (t % 4) + n)
        b = patch.pages[PAGES + 1 + t // 4][o:o + 512]
        i = FIGURES.index(name)
        out = {}
        for q in range(1024):
            v = b[q // 2] >> 4 if q % 2 == 0 else b[q // 2] & 15
            k, r = divmod(q, 256)
            if v:
                out[k % 2 * 16 + r % 16 - 1, k // 2 * 16 + r // 16 - 1] = patch.palette[16 * i + v]
        return out
    for up, low in HALVES.items():
        for n in range(NPICS):
            want = {q: {INK: INKS[up], INSIDE: BLACK, RING: OUTLINE}[v] for q, v in
                    values(*masked(patch.art.raw[up, n] + patch.art.raw[low, n]), outline=patch.outline).items()}
            a, b = shown(up, n), {(x, y + CLINES): v for (x, y), v in shown(low, n).items()}
            for name, d in (('upper half in front', {**b, **a}), ('lower half in front', {**a, **b})):
                bad = [q for q in set(d) | set(want) if d.get(q) != want.get(q)]
                if bad:
                    fl.append('%s + %s, picture %d, %s: %d pixels are not the one creature\'s (first %s)' % (up, low, n, name, len(bad), bad[0]))
    return fl


def _types_up(get):
    """v_types with the room's own creatures up already."""
    return bytes(((_w(get, TYPEPTR + 2 * k) - TYPETAB) // 2) & 0x7F | 0x80 for k in range(3))


def leaving_check(patch, states):
    """What stands on the screen leaves with the copy that wipes it: at every quarter of the picture copier the sprite groups
    still on. A group in the upper third is there while its first quarter is copied and gone at its second, one in the lower
    third the same with the third and the fourth; the figures of a talking scene that goes on never go off, one with new
    creatures is as a room. -> (cases, [faults])"""
    fl, n = [], 0
    for kind, other in (('picture', False), ('room', False), ('scene', False), ('scene', True)):
        for pc, R, mem, area in states.get(kind, [])[:3]:
            rig = Rig(patch)
            _shown_junk(rig)
            rig.page[rig.v_types:rig.v_types + 3] = b'\xFF' * 3 if other else _types_up(mem.__getitem__)
            seen, stop = [], kind_of(pc, mem.__getitem__, R)[1]
            groups = lambda: tuple(any(a[3] & 0x80 for a in rig.nm.attrs[4 * g:4 * g + 4]) for g in range(5))

            def on(sim):
                seen.append(groups())
            real = _run

            def stepped(sim, stop_, at=None):
                return real(sim, stop_, at, watch=(COPY, on))
            globals()['_run'] = stepped
            try:
                rig.run(mem.__getitem__, R, pc, {stop})
            finally:
                globals()['_run'] = real
            n += 1
            upper = [29 + 20 * g + 8 < 64 for g in range(5)]            # _shown_junk's lines
            if len(seen) < 5:
                fl.append('%s: %d copies seen, not 5' % (kind, len(seen)))
            elif kind == 'scene' and not other:
                y = [255] + [mem[LIST + 16 * k] for k in range(4)]
                if not all(all(g[k] for k in range(1, 5) if y[k] != 255) for g in seen):
                    fl.append('scene: a figure goes off during the copy: %s' % (seen,))
            else:
                want = [(1,) * 5, tuple(int(not u) for u in upper), tuple(int(not u) for u in upper), (0,) * 5]
                got = [tuple(int(x) for x in g) for g in seen[:4]]
                got = [g if kind == 'picture' else (w[0],) + g[1:] for g, w in zip(got, want)]     # (a new room's coin may be there)
                if got != want:
                    fl.append('%s: groups on at the four quarters %s, not %s' % (kind, got, want))
    return n, fl


def beam_check(patch, states, step=4):
    """No sprite is written while the beam is on it: the show hook entered at every 4th video line (step); at each attribute
    write the line must be off the group's old and new place. The result after the copy is event()'s. -> (cases, [faults])"""
    fl, n = [], 0
    for pc, R, mem, area in states.get('show', [])[:2]:
        get = mem.__getitem__
        ys = [get(LIST + 16 * k) for k in range(4)]
        for line in range(0, 312, step):
            rig = Rig(patch)
            rig.page[rig.v_types:rig.v_types + 3] = _types_up(get)
            rig.area[rig.v_room] = INROOM
            rig.page[rig.v_y:rig.v_y + 5] = bytes([255] + [y | 1 for y in ys])
            rig.nm.real, rig.nm.t_last = float(line * rig.nm.t_line), rig.nm.R[25]
            hit, attr = [], rig.nm._attr

            def write(k, b, val):
                if 4 <= k < 20 and b == 0 and ys[k // 4 - 1] != 255:
                    y, at = ys[k // 4 - 1], rig.nm.line()
                    if y - 1 <= at <= y + (PLINES if k < 8 else CLINES):
                        hit.append((k, at, y))
                attr(k, b, val)
            rig.nm._attr = write
            rig.run(get, R, pc, {kind_of(pc, get, R)[1]})
            n += 1
            if hit:
                fl.append('show at line %d: sprite %d written at line %d, it stands from %d' % ((line,) + hit[0]))
    return n, fl


def scene_starts(rzx_path, most):
    """The machine at the start of the recording's scenes that play by themselves (SCENE is entered). -> [(room, regs, memory)]"""
    from . import rzx
    out = []

    class Stop(Exception):
        pass

    def on_pc(pc, sim):
        out.append((sim.memory[S('local.room.number')], list(sim.registers), bytes(sim.memory[0:65536])))
        if len(out) >= most:
            raise Stop
    try:
        rzx.trace(rzx_path, {SCENE}, on_pc)
    except Stop:
        pass
    return out


def scene_pace(patch, starts, frames=3000):
    """Each scene to its end in the simulator, the original and the build from the same state. -> [(room, frames, frames)]"""
    import tempfile
    from skoolkit.snapshot import write_snapshot
    from . import pacerun
    from .z80tonex import convert
    rows = []
    for room, R, mem in starts:
        back = _w(mem.__getitem__, R[12])
        pair = lambda i: R[i] << 8 | R[i + 1]
        regs = ['a=%d' % R[0], 'f=%d' % R[1], 'bc=%d' % pair(2), 'de=%d' % pair(4), 'hl=%d' % pair(6), 'ix=%d' % pair(8), 'iy=%d' % pair(10),
                'sp=%d' % R[12], 'i=%d' % R[14], 'r=%d' % R[15], '^a=%d' % R[16], '^f=%d' % R[17], '^bc=%d' % pair(18), '^de=%d' % pair(20),
                '^hl=%d' % pair(22), 'pc=%d' % SCENE]
        with tempfile.TemporaryDirectory() as tmp:
            z80, nex = os.path.join(tmp, 'scene.z80'), os.path.join(tmp, 'scene.nex')
            write_snapshot(z80, list(mem[RAM:]), regs, ['im=2', 'iff=1', 'border=0'])
            q = copy.copy(patch)
            q.sites = [(a, None, new) for a, old, new in patch.sites]
            convert(z80, nex, None, True, quiet=True, patch=q, keep_printer_buffer=True)
            row = [room]
            for sim, st in ((pacerun.original_sim(z80)[0], None), pacerun.converted_sim(nex, SCENE)):
                end = []

                def on_frame(f, counts):
                    if counts.get(back):
                        end.append(f)
                        return True
                pacerun.run(sim, frames, (back,), [], st=st, phase=0, on_frame=on_frame)
                row.append(end[0] if end else frames)
        rows.append(tuple(row))
    return rows


def _interrupt(sim):
    """An IM 2 interrupt accepted now, its handler run to the end (skoolkit registers: 14 I, 26 IFF)."""
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    if not R[26]:
        R[26] = 1                               # the states are taken with interrupts on in the game; DI would be a fault
    sp, back = (R[12] - 2) & 0xFFFF, R[24]
    mem[sp], mem[(sp + 1) & 0xFFFF] = back & 255, back >> 8
    R[12], R[24] = sp, mem[R[14] << 8 | 255] | mem[(R[14] << 8 | 255) + 1] << 8
    n = 0
    while R[24] != back or R[12] != (sp + 2) & 0xFFFF:
        ops[mem[R[24]]]()
        n += 1
        if n > LIMIT:
            raise ValueError('the interrupt handler does not return')


NEGATIVES = ('no figures after the copy', 'no coin in a room', 'sprites left over a picture', 'coin not emptied in the buffer',
             'coin drawn on the screen', 'creature patterns not sent', 'stores left on', 'wrong figure colour', 'no clip window',
             'outline missing', 'depth reversed', 'picture entry not hooked', 'coin does not turn',
             'R not given back', 'a creature in two colours', 'an outline across a creature', 'figures leave before the copy',
             'the beam not looked at', 'the draw at its full time')


def _broken(patch, what):
    q = copy.copy(patch)
    q.prof = patch.prof
    area, setup, page = bytearray(patch.area), bytearray(patch.stub_extra), bytearray(patch.page)
    y = patch.syms

    def put(sym, code):
        a = y[sym]
        t, o = (page, a - WINDOW) if a >= WINDOW else (area, a - AREA)
        t[o:o + len(code)] = code
    nop = lambda sym, n: put(sym, bytes(n))
    if what == 'no figures after the copy':
        nop('neg_show', 3)
    elif what == 'no coin in a room':
        put('neg_room', b'\xC9')               # RET NZ -> RET: never a coin with a new room
    elif what == 'sprites left over a picture':
        nop('neg_hide', 3)
    elif what == 'coin not emptied in the buffer':
        i = y['neg_blank'] - WINDOW             # LD (DE),A / INC E / LD (DE),A
        assert page[i:i + 3] == b'\x12\x1C\x12'
        put('neg_blank', b'\0\x1C\0')
    elif what == 'coin drawn on the screen':
        nop('neg_away', 2)                      # JR C -> NOP: always the original's drawing
    elif what == 'creature patterns not sent':
        nop('neg_upload', 2)
    elif what == 'R not given back':
        area[y['e_show'] - AREA + 3] ^= 1       # the byte enter adds to R
    elif what == 'coin does not turn':
        put('neg_coin', b'\xC9')               # RET NC -> RET
    elif what == 'figures leave before the copy':
        put('p_up', b'\x0E\x01\xC3' + y['neg_low'].to_bytes(2, 'little'))   # LD C,1 / JP to p_low's CALL hide: all of them at once
    elif what == 'the beam not looked at':
        put('beam', b'\xB7\xC9')               # OR A / RET: never on a figure
    elif what == 'no clip window':
        i = y['neg_clip'] - SETUP_ORG
        setup[i + 3], setup[i + 7] = 0, 191
    elif what == 'depth reversed':
        i = setup.index(b'\xED\x91\x15\x01')
        setup[i + 3] = 0x41                     # sprite 0 on top
    elif what == 'wrong figure colour':
        i = y['colours'] - SETUP_ORG + 1
        setup[i] ^= 0x02
    q.area, q.stub_extra, q.page = bytes(area), bytes(setup), bytes(page)
    q.palette = bytes(setup[y['colours'] - SETUP_ORG:y['colours'] - SETUP_ORG + len(patch.palette)])
    q.pages = dict(patch.pages)
    q.pages[CODE] = q.page + bytes(PAGE8K - len(q.page))
    q.extra_banks = dict(patch.extra_banks)
    q.extra_banks[CODE // 2] = q.pages[CODE] + bytes(PAGE8K)
    q.sites = [(a, old, q.area if a == AREA else new) for a, old, new in patch.sites]
    if what == 'stores left on':
        q.sites = [s for s in q.sites if s[0] != LINE]
    elif what == 'picture entry not hooked':
        q.sites = [s for s in q.sites if s[0] != PICTURE]
    elif what == 'the draw at its full time':
        q.sites = [(a, old, SLOW if a == LINE else new) for a, old, new in q.sites]     # the stores as loads, no time won: the first build
    elif what == 'outline missing':
        q.pages.update(make_pages(_bare(patch.art)))
    elif what == 'a creature in two colours':
        i = 16 * FIGURES.index(HALVES['CREATURE8']) + INK
        q.palette = patch.palette[:i] + bytes([YELLOW]) + patch.palette[i + 1:]
    elif what == 'an outline across a creature':
        a = copy.copy(patch.art)
        a.val = {k: picture(k[0], b, patch.outline) for k, b in patch.art.raw.items()}
        q.pages.update(make_pages(a))
    return q


def _bare(art):
    a = copy.copy(art)
    a.val = {k: picture(k[0], b, False, art.mate(*k)) for k, b in art.raw.items()}
    return a


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---- the two whole games side by side --------------------------------------------------------------------------------------------

def free_check(z80, nex, patch, start, held='', frames=1500, warm=0):
    """The original snapshot and the build, free running with the same keys, at every pass (PASS): the memory the same but for
    the buffer's coin, the screen under the sprites, the saved boxes, the hooks and the dead stack; screen + sprites against
    the original's screen. -> (Counter, [faults])"""
    from . import pacerun
    c, bad = collections.Counter(), []

    def play(sim, st, phase):
        seen = []
        ops = sim.opcodes
        call = ops[0xCD]

        def hooked():
            if sim.registers[24] == PASS:
                m = sim.memory
                seen.append((bytes(m[a] for a in range(SCREEN, 65536)), sim.registers[12], list(st['sprites']()) if st and callable(st.get('sprites')) else None))
            call()
        ops[0xCD] = hooked
        try:
            r = pacerun.run(sim, frames, (PASS,), pacerun.schedule(start, [k for k in held.split(',') if k], warm), st=st, phase=phase, warm=warm)
        finally:
            ops[0xCD] = call
        return seen, r
    osim, snap = pacerun.original_sim(z80)
    a, ra = play(osim, None, snap.tstates)
    bsim, st = pacerun.converted_sim(nex, snap.pc)
    b, rb = play(bsim, st, snap.tstates)
    c['passes original'], c['passes build'] = len(a), len(b)
    if abs(len(a) - len(b)) > 1 or not a:
        bad.append('passes: %d in the original, %d in the build' % (len(a), len(b)))
    changed = {q + i for q, old, new in patch.sites for i in range(len(new))}
    for n, ((x, sp, _), (y, sq, _)) in enumerate(zip(a, b)):
        c['passes compared'] += 1
        gx, gy = (lambda q, m=m: m[q - SCREEN] for m in (x, y))
        skip = coin_cells(gx)
        skip |= changed | {q + TOBUF for q in skip}
        for k in range(4):                      # the box the figure was last shown in, and its saved bytes
            r = LIST + 16 * k
            size = 3 * gx(r + 4)
            s = _w(gx, r + 6)
            skip.update(range(s, s + size))
            adr = _w(gx, r + 11)
            if gx(r + 13) != 255:
                line = gx(r + 13)
                for i in range(gx(r + 4)):
                    yy = line + i
                    base = SCREEN | (yy & 0xC0) << 5 | (yy & 7) << 8 | (yy & 0x38) << 2
                    skip.update(base + (adr & 31) + j for j in range(3))
        diff = [q for q in range(SCREEN, 65536) if x[q - SCREEN] != y[q - SCREEN] and q not in skip and
                not AREA <= q < AREA_END and not sp - 2 * SLACK <= q < sp]
        c['bytes compared'] += 65536 - SCREEN - len(skip)
        if sp != sq:
            bad.append('pass %d: stack %04X / %04X' % (n, sp, sq))
        if diff:
            bad.append('pass %d: %d bytes differ, first %s' % (n, len(diff), ' '.join('%04X:%02X/%02X' % (q, gx(q), gy(q)) for q in diff[:5])))
        if len(bad) > 4:
            break
    c['pace x1000'] = round(1000 * len(b) / max(1, len(a)))
    free_check.last = (a, b)
    return c, bad


# ---- auto --------------------------------------------------------------------------------------------------------------------------

def _notes_line(name):
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'games', ENGINE + '.md')
    for line in open(path, encoding='utf-8').read().splitlines():
        if line.startswith('- %s:' % name):
            return line.split(':', 1)[1].strip()
    return ''


def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=6)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    late = [k for k in KINDS if not states.get(k)]
    if late:                    # a kind the window does not reach: its first calls in the recording, compared as unit cases
        states.update(seek_states(patch, r, late))
        say('Seek      : not in the window, taken from the whole recording: %s' % ', '.join('%s %d' % (k, len(states[k])) for k in late))
    for k in KINDS:
        if not states.get(k):
            fails['no %s event anywhere' % k] = 1
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:                   # the scenes that play by themselves: a short run takes the first two, any longer one all eight
        starts = scene_starts(r, 2 if quick and quick <= 2000 else 8)
        rows = scene_pace(patch, starts)
        slow = [t for t in rows if not SCENE_PACE[0] <= t[1] / t[2] <= SCENE_PACE[1]]
        say('Scenes    : %s -> %s' % ('; '.join('room %d: %d frames, the original %d (%.3f)' % (n, y, x, x / y) for n, x, y in rows),
                                      'PASSED' if rows and not slow else 'FAILED'))
        if slow or not rows:
            fails['pace of a scene that plays by itself'] = len(slow) or 1
        from . import visiblecheck
        visiblecheck.report(runchecks.RUN, VISIBLE_METHOD, c['visible cells checked'], c['visible cells figure'], c['visible cells original'])
        if c['visible cells figure'] or not c['visible cells original']:
            fails['visible colour cells'] = 1
        clean, outcome = not fails, {}
        for name, q in negative_patches(patch):
            uq = unit_tests(q, states, neg=True)
            caught = any(k.endswith('FAIL!') for k in uq)
            if not caught and name == 'the draw at its full time':
                caught = any(not SCENE_PACE[0] <= x / y for n, x, y in scene_pace(q, starts[:1]))
            elif not caught:
                cq = verify(q, r, stop=quick, abort=True)[0]
                caught = any(k.endswith('!') for k in cq)
            outcome[name] = caught
        runchecks.negatives(runchecks.RUN, outcome if clean else {k: None for k in outcome},
                            why='' if clean else 'the build itself fails its verify: the controls do not count')
        missed = [k for k, v in outcome.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught%s' % (len(outcome) - len(missed), len(outcome), '' if clean else ' (not counted: the build fails its own verify)'))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('interrupt') or 'FAIL' in k))
    say('Interrupt : %d cases inside the hooks ok' % sum(v for k, v in u.items() if k.startswith('interrupt') and k.endswith('ok')))
    say('Verify    : %s  %d frames: %s -> %s' % (os.path.basename(r), c['frames'], ', '.join(
        '%d %s' % (c[k], k) for k in ('draws', 'shows', 'scenes', 'rooms', 'builds', 'coins', 'pictures')),
        'IDENTICAL' if not fails else 'FAILED %s' % fails))
    say('Visible   : %d cells checked, %d hold a figure colour in the build, %d in the original' % (
        c['visible cells checked'], c['visible cells figure'], c['visible cells original']))
    for k in ('drawn pixels against the original', 'sprite pixels compared', 'figure ink pixels against the original\'s screen',
              'shows with the player', 'pattern bytes sent while a sprite showed the pattern'):
        say('            %s: %d' % (k, c[k]))
    for k in ('show', 'scene', 'room', 'build', 'coin', 'picture', 'draw'):
        if c[k + 's']:
            say('Pace      : %s: %.2f calls a frame, %d T more a call (mean), %d (worst)' % (
                k, c[k + 's'] / max(1, c['frames']), c['T ' + k] / c[k + 's'], c['worst T ' + k]))
    for k, v in ex.items():
        say('            %s %s' % (k, str(v)[:400]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (figures and coin as sprites, shown at each box copy)' % ENGINE)
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}     # the outline's on/off option: figpaint
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    recs = list(a.rzx or [])
    if recs:
        c, bad = free_check(z80, os.path.join(out, name + '_sprites.nex'), patch, _notes_line('Pace start'), 'P')
        say('Free run  : %d passes of both games compared (%d bytes), %d / %d passes -> %s' % (
            c['passes compared'], c['bytes compared'], c['passes build'], c['passes original'], 'IDENTICAL' if not bad else 'FAILED %s' % bad[:3]))
        ok = ok and not bad
    for i, r in enumerate(recs):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
