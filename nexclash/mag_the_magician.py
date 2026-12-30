"""Mag the Magician (Radastan, 2017, 48K): the player and the creatures as hardware sprites that glide from step to step.
Facts and design: games/mag_the_magician.md; hooks: asm/mag_the_magician_hooks.asm; the game's places:
docs/sites/mag_the_magician.json (no game address stands in this module).

The game draws every figure as an opaque tile, 8 dots further once in 4 frames, and puts the scenery back itself before the next. In
the build the figure's tile is not drawn, its time is waited out, and a sprite shows it; once a frame, above the picture, the
interrupt moves every sprite 2 dots on towards the place the game gave it last.

verify() runs two whole games in step (Duo): the original on the recording, and the build with its real hooks on a model of the
Next, fed with the original's port reads and interrupts. At every hook all registers and all memory are compared; after every hook
and interrupt every sprite, with a picture the checker lays out itself from the original's screen and picture data; once a pass, and
all through a room's drawing and a fade, the whole picture against the original's.
"""
import collections
import copy
import hashlib
import json
import os
import random

from . import enginekit, figoutline, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

GAME = 'mag_the_magician'
T = sitetable.load(GAME)
S = T.site
L = lambda n: S('local.' + n)
BANK, PAGE = hwaddr.BANK_SIZE, 0x2000                # not-address: an 8K page
ROM_ORG, ROM_END = 0x386E, 0x3D00                    # not-address: the 48K ROM's free bytes
ISR, ISR_ON = 0x0038, 0x003D                         # not-address: the ROM's interrupt handler, and past its patched bytes
ALT_PAGE, HOOK_PAGE, PAT_PAGE, LOW_PAGE = 24, 25, 26, 27     # not-address: Next pages: alt ROM image, hooks, patterns, the ROM's lower half
SLOT6, HOME6 = 0xC000, 0                             # not-address: memory slot 6 and the game's own page there
SCREEN, ATTR = hwaddr.SCREEN, hwaddr.ATTR
SCREEN_END = ATTR + hwaddr.ATTR_SIZE

TILE = 36                                            # not-address: bytes of a tile: 16 lines of two bytes, four colours
FIRST = 58                                           # the first creature's tile
KINDS = ('player',) * 4 + ('troll',) * 2 + ('knight',) * 2 + ('skeleton',) * 2
NAMES = ['%s:%d' % (k, i - KINDS.index(k)) for i, k in enumerate(KINDS)]
GROUP = {'player': 0, 'troll': 1, 'knight': 2, 'skeleton': 3}       # its 16 colours
GFX_MD5 = '0061e606eb4964998dd0160b0ab69341'                        # graphics()
WINDOW = (48, 207, 32, 159)                          # not-address: the room's dots, x and y; the sprites are clipped to them
STEP = 2                                             # dots a frame

PLAYER = tuple(L('player.' + n) for n in ('start', 'step_right', 'step_left', 'stand_left', 'stand_right'))
ONE = (L('first.pose_one'), L('first.pose_two'))
TWO = (L('second.pose_one'), L('second.pose_two'))
ROOM = (L('room.gone_item'), L('room.tile'), L('room.open_door'))
FADE, PASS = L('fade.step'), S('main.loop')
WHO = {**dict.fromkeys(PLAYER, 0), **dict.fromkeys(ONE, 1), **dict.fromkeys(TWO, 2)}
SECTION = {**dict.fromkeys(PLAYER, 'player drawn'), **dict.fromkeys(ONE + TWO, 'creatures drawn'), **dict.fromkeys(ROOM, 'tiles of a room'),
           FADE: 'steps of a fade', ISR: 'interrupts'}
EXITS = {a: ISR_ON if a == ISR else a + 3 for a in SECTION}          # not-address: a CALL or LD HL,nn is 3 bytes
MARKS = frozenset(EXITS) | {PASS}
CMP = hooklib.CMP_R                                  # every register, R, A' and F' too
SP, R_, PC, TS, IFF = hooklib.SP, hooklib.R, hooklib.PC, hooklib.T, hooklib.IFF
DEAD = 96                                            # not-address: dead stack below SP at the compare points
ISR_T = 64 * 224                                     # not-address: T from the interrupt to the picture's first line
VIS_METHOD = 'once a pass: the four cells of every figure on the build\'s own screen against the scenery the original held there before it drew the figure'

BODY, INSIDE, OUTLINE = 1, 2, 3
DIM = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6)          # not-address: the computer's colours, RRRGGGBB
BRIGHT = (0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)       # not-address: the bright ones
OWN = {'player': 71, 'troll': 68, 'knight': 68, 'skeleton': 7}      # not-address: entry 1 of each kind, a colour cell's value
CELLS = {('player', 0): (71,) * 4, ('player', 1): (71,) * 4, ('troll', 0): (68, 4, 66, 2), ('troll', 1): (68, 4, 2, 66),      # not-address: colours
         ('knight', 0): (68, 4, 68, 4), ('knight', 1): (68, 4, 68, 4), ('skeleton', 0): (69, 7, 71, 7), ('skeleton', 1): (69, 7, 71, 7)}
FREE = (1, 65, 2, 66, 3, 67, 4, 68, 5, 69, 70, 71)                  # not-address: entries 4-15, the same way


def hue(attr):
    return (BRIGHT if attr & 64 else DIM)[attr & 7]                 # not-address: the bright bit


def entry_of(kind, attr):
    return BODY if attr == OWN[kind] else 4 + FREE.index(attr)


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_mag_the_magician(snap):
    """The detector: the unpatched game's bytes at every named site (machine included)."""
    return T.accepts(snap)


# ---- pictures ----------------------------------------------------------------------------------------------------------------

def where(i):
    return L('player.pictures') + TILE * i if i < 4 else L('tiles') + TILE * (FIRST + i - 4)


def graphics(peek):
    """The ten tiles, 36 bytes each."""
    out = [bytes(peek(where(i) + k) for k in range(TILE)) for i in range(len(KINDS))]
    if hashlib.md5(b''.join(out)).hexdigest() != GFX_MD5:
        raise ValueError('the figures\' pictures are not the expected ones')
    return out


def ink_of(tile):
    """{(x, y): colour cell} of a tile's lit dots."""
    return {(x, y): tile[32 + 2 * (y >> 3) + (x >> 3)] for y in range(16) for x in range(16) if tile[2 * y + (x >> 3)] & 0x80 >> (x & 7)}


def pattern_data(tiles, cmap=None):
    """40 patterns of 4 bits a dot: each picture 32 x 32, the tile 8 dots right and down in it."""
    out = bytearray()
    for i, tile in enumerate(tiles):
        kind = KINDS[i]
        ink = ink_of(tile)
        solid = lookcheck.filled(ink)
        val = dict.fromkeys(figoutline.outline(solid), OUTLINE)
        val.update(dict.fromkeys(solid, INSIDE))
        val.update({p: entry_of(kind, a) for p, a in ink.items()})
        val = {(x + 8, y + 8): v for (x, y), v in val.items()}
        for (n, y, b), vs in (cmap or {}).items():
            if n == NAMES[i]:
                val.update({(8 * b + k, y): v for k, v in enumerate(vs) if v and (8 * b + k, y) in val})
        for oy in (0, 16):
            for ox in (0, 16):
                out += bytes(val.get((ox + x, oy + y), 0) << 4 | val.get((ox + x + 1, oy + y), 0) for y in range(16) for x in range(0, 16, 2))
    return bytes(out)


def colours():
    """The sprites' 64 colours at the fade's steps 0-7: every step takes one from the ink, the first the brightness too."""
    out = bytearray()
    for step in range(8):
        for kind in GROUP:
            cells = [None, OWN[kind], None, None] + list(FREE)
            out += bytes(0 if a is None else hue(a) if not step else hue(max(0, (a & 7) - step)) for a in cells)
    return bytes(out)


# ---- the build ---------------------------------------------------------------------------------------------------------------

COLOURS = 'docs/profiles/mag_the_magician_colours.json'     # a painted colour map; none yet: the game's own colours
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(PAT_PAGE // 2,), count=4 * len(KINDS), body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:picture:line,byte of the picture\'s box of 32 x 32 (the tile 8 dots right and down in it); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


class Patch:
    name = 'Mag the Magician figures -> hardware sprites that glide (alt ROM stubs, one hook page)'
    hook_page_data = b''
    uses_printer_buffer = False

    def __init__(self, prof=None, glide=True, cmap=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.glide, self.cmap, self.tail_addr = glide, colour_map() if cmap is None else cmap, None
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, self.regblock), (ROM_ORG, self.regblock + 20), True
        rom = rom48()
        page, low = bytearray(rom[PAGE:BANK]), bytearray(rom[:PAGE])
        if self.regblock + 20 > ROM_END or any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page[ROM_ORG - PAGE:self.regblock - PAGE] = self.rom_code
        if bytes(low[ISR:ISR_ON]) != b'\xF5\xE5\x2A\x78\x5C':        # PUSH AF / PUSH HL / LD HL,(FRAMES)
            raise ValueError('not Sinclair\'s 48K ROM')
        low[ISR:ISR + 3] = b'\xC3' + self.syms['e_isr'].to_bytes(2, 'little')
        self.page, self.altrom_low = bytes(page), (LOW_PAGE, bytes(low))
        code, table = bytearray(bytes.fromhex(h['page'])), colours()
        code[self.syms['v_glide'] - SLOT6] = int(glide)
        at = self.syms['t_colours'] - SLOT6
        code[at:at + len(table)] = table
        self.hook_page = bytes(code).ljust(PAGE, b'\0')
        setup, self.setup_call = bytearray(bytes.fromhex(h['setup'])), self.syms['setup']
        at = self.syms['palette'] - self.setup_call
        setup[at:at + 64] = table[:64]
        self.stub_extra = bytes(setup)
        to = lambda e: b'\xCD' + self.syms[e].to_bytes(2, 'little')
        names = {**dict.fromkeys(PLAYER, 'e_ply'), **dict.fromkeys(ONE, 'e_one'), **dict.fromkeys(TWO, 'e_two'), **dict.fromkeys(ROOM, 'e_tile'),
                 FADE: 'e_fade'}
        by = {T.site(s['name']): s['name'] for s in T.data['sites'] if s.get('kind', 'code') == 'code'}
        self.sites = [(a, T.expected(by[a])[:3], to(e)) for a, e in sorted(names.items())]
        self.extra_banks = {}

    def patterns(self, tiles):
        return pattern_data(tiles, self.cmap)

    def banks_of(self, tiles, cmap):
        return {PAT_PAGE // 2: pattern_data(tiles, cmap).ljust(PAGE, b'\0') + self.altrom_low[1]}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Mag the Magician patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                                  # the converter's snapshot has no machine field: the table reads this
            machine = '48K'
            memory = bytes(BANK) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Mag the Magician dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        tiles = graphics(View.memory.__getitem__)
        for a, old, new in self.sites:
            if bytes(ram[a - BANK:a - BANK + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - BANK:a - BANK + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:BANK]), bytes(ram[BANK:2 * BANK]), bytes(ram[2 * BANK:])
        tailplace.place(self, snap)
        self.extra_banks = {ALT_PAGE // 2: self.page + self.hook_page, **self.banks_of(tiles, self.cmap)}
        self.start_pictures = recipe(self.cmap)


def recipe(cmap=None):
    """The patterns as the Next makes them at start-up from the player's copy of the game: a bit for each colour cell's dots, the
    outside flooded, the outline beside the drawn dots."""
    r, ink, out, line = startpics.Recipe(), 15, 16, 32
    r.dest(PAT_PAGE // 2)
    for i, kind in enumerate(KINDS):
        r.size(32, 32)
        for q in range(4):
            r.read(1 << q, where(i) + 16 * (q >> 1) + (q & 1), 1, 8, line=2, x=8 + 8 * (q & 1), y=8 + 8 * (q >> 1))
        r.flood(ink | out, 0, out)
        r.near(ink, ink, line)
        r.map({0: INSIDE, line: INSIDE, out: 0, out | line: OUTLINE, **{1 << q: entry_of(kind, a) for q, a in enumerate(CELLS[kind, i & 1])}})
        rows = [(8 * b, y, v) for (n, y, b), v in (cmap or {}).items() if n == NAMES[i] and any(v)]
        if rows:
            r.paint(rows)
        r.cut([(0, 0), (16, 0), (0, 16), (16, 16)])
        r.mark()
    return r


def figures():
    return {n: (2, [4 * i + k for k in range(4)]) for i, n in enumerate(NAMES)}


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

def map_key(k):
    if not isinstance(k, str):
        return k
    kind, n, at = k.split(':')
    y, b = at.split(',')
    return kind + ':' + n, int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(rc.HERE, p)
    return {map_key(k): v for k, v in coloursheet.load(p).items()} if os.path.exists(p) else {}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow."""
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'mag_the_magician-1: KIND:picture:line,byte',
            'inputs': hashlib.md5(b''.join(graphics(peek))).hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from . import recolour as rc
    have, p, at = rc.banks(nex), Patch(cmap={}), ROM_ORG - PAGE
    if have.get(ALT_PAGE // 2, b'')[at:at + len(p.rom_code)] != p.rom_code:
        raise ValueError('not a Mag the Magician sprite build of this version')
    out, changed = rc.splice(nex, p.banks_of(graphics(rc.nex_peek(nex)), {map_key(k): v for k, v in cmap.items()}))
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint)."""
    return figures()


def build(z80, out, name, say=print):
    """The plain, the sprite and the option's build with their boot checks. -> (ok, patch)"""
    from . import z80tonex as zt
    path = lambda end: os.path.join(str(out), name + end)
    state = {'ok': True}

    def one(label, end, patch):
        zt.convert(str(z80), path(end), None, True, quiet=True, patch=patch)
        b = tailplace.boot_check(path(end), str(z80), patch)
        with open(path(end), 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path(end)), md5, 'OK' if not b else 'MISMATCH %s' % str(b[:3])[:200]))
        state['ok'] = state['ok'] and not b
        return patch
    one('Plain', '.nex', tailplace.PlainAltrom())
    first = one('Sprites', '_sprites.nex', Patch())
    state['ok'] = startpics.told(path('_sprites.nex'), first, say) and state['ok']
    one('Whole steps', '_steps.nex', Patch(glide=False))
    toggles = {'Original steps': {'logic': False, 'what': 'figures jump 8 dots at a time as in the original, no gliding',
                                  'default': name + '_steps.nex', 'loading': None, 'colours': {}}}
    with open(path('_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return state['ok'], first


# ---- the two machines --------------------------------------------------------------------------------------------------------

class Model(hooklib.NextModel):
    """The Next as the hooks see it: pages in slot 6 as swaps, the sprites, their colours, the clock."""

    def __init__(self, sim, pages, **kw):
        self.pages, self.at, self.home, self.pal, self.clip = pages, HOME6, None, {}, [0, 255, 0, 191]
        hooklib.NextModel.__init__(self, sim, **kw)
        self.nr[0x56] = HOME6

    def nextreg(self, reg, v):
        if reg == 0x56 and v != self.at:
            m = self.sim.memory
            if self.at == HOME6:
                self.home = bytes(m[SLOT6:SLOT6 + PAGE])
            else:
                self.pages[self.at] = bytes(m[SLOT6:SLOT6 + PAGE])
            m[SLOT6:SLOT6 + PAGE] = self.home if v == HOME6 else self.pages[v]
            self.at = v
        elif reg == 0x19:
            self.clip = (self.clip + [v])[-4:]       # the build writes all four, from index 0
        elif reg == 0x41:
            self.pal[self.nr.get(0x40, 0)] = v
        hooklib.NextModel.nextreg(self, reg, v)

    def write_port(self, regs, port, value, *x):
        if port & 1:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def record(self, k):
        """The hooks' record k, the game's own page in: (on, x, y, goal x, goal y, pattern)."""
        return tuple(self.pages[HOOK_PAGE][16 * k:16 * k + 6])

    def figure(self, k, dx=0, dy=0, clip=True):
        """{(x, y): (colour, value)} of record k's four sprites, dx, dy further."""
        out = {}
        for a in self.attrs[4 * k:4 * k + 4]:
            if not a[3] & 0x80:
                continue
            if not (a[3] & 0x40 and a[4] & 0x80) or a[2] & 0x0F or a[4] & 0x3F:
                raise ValueError('not a plain 4-bit sprite: %s' % a)
            x0, y0, base = a[0] - 32 + dx, a[1] - 32 + dy, (a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0)
            for i, b in enumerate(self.pattern[base:base + 128]):
                if b:
                    for j, v in ((0, b >> 4), (1, b & 15)):
                        x, y = x0 + 2 * (i & 7) + j, y0 + (i >> 3)
                        if v and (not clip or self.clip[0] <= x <= self.clip[1] and self.clip[2] <= y <= self.clip[3]):
                            out[(x, y)] = (self.pal[16 * (a[2] >> 4) + v], v)
        return out


class Stop(Exception):
    pass


class Ports:
    """Port reads of one game, from a queue or from keys held down."""

    def __init__(self, log=None):
        self.queue, self.log, self.short, self.held = collections.deque(), log, 0, None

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


_RENDER = {}


def render(m):
    """A screen's 192 x 256 dots as colours."""
    np = _np()
    if not _RENDER:
        _RENDER['at'] = np.array([(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(192)])[:, None] + np.arange(32)[None]
        _RENDER['ink'] = np.array([hue(a & 0x47) for a in range(256)], np.uint8)                       # not-address: a colour cell's bits
        _RENDER['paper'] = np.array([hue(a & 0x40 | a >> 3 & 7) for a in range(256)], np.uint8)        # not-address: the same
    a = np.frombuffer(bytes(m[SCREEN:SCREEN_END]), np.uint8)
    bits = np.unpackbits(a[_RENDER['at']], axis=1)
    cell = np.repeat(np.repeat(a[ATTR - SCREEN:].reshape(24, 32), 8, 0), 8, 1)
    return np.where(bits, _RENDER['ink'][cell], _RENDER['paper'][cell])


class Duo:
    """The original and the build in step. The original runs a frame of a recording (fetches and port reads); the build runs the
    same fetches with the same reads and interrupts between the hooks, and its real hook code at each site. An interrupt the
    original takes inside a displaced piece comes to the build at that piece's end."""

    def __init__(self, patch, mem, regs, c=None, ex=None, seen=None, own=None):
        from skoolkit import CSimulator
        from .build import rom48
        from .sk import rw_simulator
        if CSimulator is None:
            raise RuntimeError('SkoolKit\'s compiled simulator is needed for this verify')
        self.patch = patch
        self.c = collections.Counter() if c is None else c
        self.ex = collections.defaultdict(list) if ex is None else ex
        self.seen, self.own = seen or spritecheck.Passes(), own or lookcheck.Own()
        self.tiles = graphics(mem.__getitem__)
        rom, ram = rom48(), bytes(mem[SCREEN:0x10000])
        self.o = CSimulator(bytearray(rom) + ram, config={'int_active': 0})
        self.b = CSimulator(bytearray(patch.altrom_low[1] + patch.page) + ram, config={'int_active': 0})
        self.om, self.bm, self.oR, self.bR = self.o.memory, self.b.memory, self.o.registers, self.b.registers
        for a, _old, new in patch.sites:
            self.bm[a:a + len(new)] = new
        for i, v in enumerate(regs):
            self.oR[i] = self.bR[i] = v
        self.reads = []
        self.ot, self.bt = Ports(self.reads), Ports()
        self.o.set_tracer(self.ot)
        self.b.set_tracer(self.bt)
        self.py = rw_simulator()(self.bm, {}, config={'int_active': 0})
        self.nx = Model(self.py, {HOOK_PAGE: patch.hook_page, PAT_PAGE: patch.patterns(self.tiles).ljust(PAGE, b'\0')})
        self.skip = sorted([(SCREEN, SCREEN_END)] + [(a, a + len(n)) for a, _o, n in patch.sites])
        self.frame, self.site, self.late, self.lost, self.n = 0, None, 0, False, 0
        self.figs, self.level, self.want, self.bare, self.force, self.keep, self.speed, self.dead, self.new, self.ghosts, self.drift = {}, 0, {}, {}, None, None, 0, {}, False, [], 0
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
        if tuple(nx.clip) != WINDOW or nx.nr.get(0x15) != 1:
            self.fail('the start-up leaves the sprites or their window wrong', nx.clip)

    # ---- running
    def go(self, stop, limit=3000000, at=None):
        """The hook until `stop`; at: an interrupt before that instruction."""
        R, ops, m, n = self.py.registers, self.py.opcodes, self.bm, 0
        while True:
            if n == at:
                sp = R[SP] = R[SP] - 2
                m[sp], m[sp + 1] = R[PC] & 255, R[PC] >> 8
                R[PC], R[IFF] = ISR, 0
                while R[SP] != sp + 2:
                    ops[m[R[PC]]]()
                if R[PC] == stop:
                    return n
            ops[m[R[PC]]]()
            n += 1
            if R[PC] == stop:
                return n
            if n > limit:
                return 0

    def fail(self, key, *info):
        self.c[key + '!'] += 1
        if len(self.ex[key]) < 4:
            self.ex[key].append((self.frame,) + info)

    def run_frame(self, fetch, reads=()):
        R = self.oR
        self.ot.queue.extend(reads)
        left, state, stops = fetch, [fetch], MARKS

        def cb(fc, _pc, _t):
            state[0] = fc
            if fc > 0 and R[PC] in stops:
                raise Stop
        while left > 0:
            pc = R[PC]
            if self.site is not None and pc == EXITS[self.site]:
                self.leave()
            if self.site is None and not self.lost:
                if pc in EXITS:
                    self.enter(pc)
                elif pc == PASS:
                    self.round()
                    if self.force:                           # a scene: both games go on somewhere else
                        values, at = self.force
                        self.force = None
                        for q in (self.o, self.b):
                            for a, v in values.items():
                                q.memory[a] = v
                            if at:
                                q.registers[SP] -= 2
                                sp = q.registers[SP]
                                q.memory[sp], q.memory[sp + 1] = PASS & 255, PASS >> 8
                                q.registers[PC] = at
                        self.c['scenes begun'] += 1
                        if at:
                            continue
            stops = (EXITS[self.site],) if self.site is not None else MARKS
            done = True
            try:
                self.o.exec_frame(left, None, cb)
            except Stop:
                done = False
            if self.site is None and not self.lost:
                self.follow(left if done else left - state[0])
            left = 0 if done else state[0]
        if self.ot.queue:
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
        if self.drift:
            self.drifting(n)
            return
        self.b.exec_frame(n, None, None)
        if self.bR[PC] != self.oR[PC] or self.bt.queue or self.bt.short:
            self.fail('the build is at another place', hex(self.oR[PC]), hex(self.bR[PC]), len(self.bt.queue), self.bt.short)
            self.lost = True

    def drifting(self, n):
        """A step of a fade: its loop takes a few instructions more for a coloured cell than for a black one, and a figure's cells are
        black in the build. So the two may stand apart there, by no more than those cells explain; at the next hook they must not."""
        R, B = self.oR, self.bR

        def alike():
            return all(R[i] == B[i] for i in CMP + [PC] if i != R_)

        def run(most, there):
            def cb(fc, _pc, _t):
                if fc > 0 and there():
                    raise Stop
            try:
                self.b.exec_frame(most, None, cb)
            except Stop:
                return True
            return False
        if B[PC] != FADE or n > 40:                          # not-address: a step's end, waiting for the original
            run(n, lambda: B[PC] == FADE)
        if R[PC] == FADE and B[PC] != FADE:
            run(400, lambda: B[PC] == FADE)                  # not-address: instructions, 48 cells' worth
        self.drift += 1
        if alike() and (R[PC] == FADE or not FADE - 8 < R[PC] < FADE + 0x48):       # not-address: the fade's own code
            B[R_], self.drift = R[R_], 0                     # the game never reads R
            self.c['fade steps back in step'] += 1

    def same(self, what):
        """Registers and memory of both games."""
        o, b, R = self.om, self.bm, self.oR
        sp = R[SP]
        bad = [i for i in CMP if R[i] != self.bR[i]]
        pair = {2, 3}                                        # not-address: B and C, popped as a pair
        if bad and set(bad) <= pair and any(self.dead.get(k) == (R[3], self.bR[3]) and self.dead.get(k + 1) == (R[2], self.bR[2])
                                            for k in range(sp - DEAD, sp + DEAD)):
            self.c['registers with a reserved word nothing wrote'] += 1
            bad = []
        if bad:
            self.fail('registers differ', what, [(i, R[i], self.bR[i]) for i in bad])
        pos = SCREEN
        for a, e in sorted(self.skip + [(sp - DEAD, sp)]) + [(0x10000, 0x10000)]:      # not-address: the end
            if pos < a and o[pos:a] != b[pos:a]:
                bad = [k for k in range(pos, a) if o[k] != b[k]]
                left = [k for k in bad if self.dead.get(k) != (o[k], b[k])]
                self.c['bytes of the stack reserved, not written yet'] += len(bad) - len(left)
                if left:
                    k = left[0]
                    self.fail('memory differs', what, hex(k), o[k], b[k])
                    break
            pos = max(pos, e)
        self.c['states compared'] += 1

    def bury(self):
        """The dead bytes below SP after a hook: the game reserves room for its variables there without writing it."""
        sp = self.oR[SP]
        self.dead.update({k: (self.om[k], self.bm[k]) for k in range(sp - DEAD, sp)})

    # ---- a hook's section
    def args(self):
        """(row, column, picture's address) on the original's stack before the CALL."""
        m, sp = self.om, self.oR[SP]
        return m[sp], m[sp + 2], m[sp + 4] | m[sp + 5] << 8

    def enter(self, pc):
        self.site, self.late, self.t0, self.coming, self.new = pc, 0, self.oR[TS], None, False
        self.n += 1
        if self.drift and pc != ISR:
            self.fail('the build is at another place', SECTION[pc], hex(self.bR[PC]))
        if (pc != ISR or self.n % 8 == 0) and not self.drift:
            self.same(SECTION[pc])
        o = self.om
        if self.keep is not None and pc != ISR and self.c['kept %s' % hex(pc)] < 3 and self.n % 7 == 0:
            self.c['kept %s' % hex(pc)] += 1
            nx = self.nx
            self.keep.append((pc, bytes(self.bm), list(self.bR), {k: bytes(v) for k, v in nx.pages.items()}, [list(a) for a in nx.attrs], dict(nx.pal)))
        if pc in WHO:
            row, col, gfx = self.args()
            self.show(WHO[pc], row, col, gfx)
        elif pc in ROOM:
            row, col, gfx = self.args()
            for k, f in list(self.figs.items()):
                if abs(f['row'] - row) < 2 and abs(f['col'] - col) < 2:
                    self.ghosts.append(self.figs.pop(k))     # the original shows the rest of it until that is drawn over too
            n = (gfx - L('tiles')) // TILE
            if n >= FIRST:
                who = [k for k, way, at in ((1, 'one_way', 'one_row'), (2, 'two_way', 'two_row'))
                       if o[L('var.' + way)] and (o[L('var.' + at)], o[L('var.' + at) + 1]) == (row, col)]
                if not who:
                    self.fail('a creature of a room that is neither of its two', row, col, n)
                else:
                    if who[0] in self.figs:                  # the last room's: the original shows it until something is drawn over it
                        self.ghosts.append(self.figs.pop(who[0]))
                        self.c['creatures of the last room gone early'] += 1
                    self.show(who[0], row, col, gfx)
                    self.bare[who[0]] = None                 # the original never shows the empty cell
        elif pc == FADE:
            self.picture()                                   # the step before is done
            step = 17 - (self.oR[hooklib.B])                 # not-address: its 16 steps
            if step < 8:
                self.level = step
            elif step == 8:
                self.figs = {}
        elif pc == ISR:
            for f in self.figs.values():
                for a, g in (('x', 'gx'), ('y', 'gy')):
                    d = f[g] - f[a]
                    f[a] += max(-STEP, min(STEP, d))
                f['age'] += 1
                self.c['frames a figure %s' % ('stands' if (f['x'], f['y']) == (f['gx'], f['gy']) else 'glides')] += 1

    def show(self, k, row, col, gfx):
        i = [where(i) for i in range(len(KINDS))].index(gfx)
        x, y, old = 8 * col, 8 * row, self.figs.get(k)
        if not old and self.level:
            self.level = 0
        step = old and self.patch.glide and max(abs(x - old['gx']), abs(y - old['gy'])) <= 8
        if step and (old['x'], old['y']) != (old['gx'], old['gy']):
            self.c['steps cut short'] += 1
        if old and (x, y) != (old['gx'], old['gy']):
            self.c['steps'] += 1
            self.c['steps of more than a cell'] += max(abs(x - old['gx']), abs(y - old['gy'])) > 8
        self.figs[k] = dict(row=row, col=col, pic=i, gx=x, gy=y, x=old['gx'] if step else x, y=old['gy'] if step else y, age=0)
        img = render(self.om)[y:y + 16, x:x + 16].copy()
        for j, f in self.figs.items():                       # a figure still standing there is no scenery
            if j != k and abs(f['row'] - row) < 2 and abs(f['col'] - col) < 2:
                img = None
                break
        self.bare[k] = img if not k else _np().zeros((16, 16), _np().uint8)      # a creature walks on empty cells only: black
        self.new = not old
        self.coming = k

    def leave(self):
        """The original has done the displaced piece: the build's hook, then the interrupts it missed."""
        pc, R = self.site, self.bR
        took = self.oR[TS] - self.t0
        if not self.hook(pc, None if self.late else took):
            self.lost, self.site = True, None
            return
        self.site = None
        self.bt.queue.extend(self.reads)
        self.reads.clear()
        if not self.late:
            self.bury()
        if pc != ISR and not self.late:
            self.same(SECTION[pc] + ', after')
        self.drift += pc == FADE
        self.look(pc)
        if self.coming is not None:
            self.looks(self.coming)
        if pc in ROOM and self.n % 8 == 0:
            self.picture()
        for _ in range(self.late):
            sp = R[SP]
            self.b.accept_interrupt(R, self.bm, 0)
            for f in self.figs.values():
                for a, g in (('x', 'gx'), ('y', 'gy')):
                    f[a] += max(-STEP, min(STEP, f[g] - f[a]))
            if not self.hook(ISR, None):
                self.lost = True
                return
            self.look(ISR)

            def back(_f, _p, _t):
                if R[SP] == sp:
                    raise Stop
            try:
                self.b.exec_frame(1 << 20, None, back)
            except Stop:
                pass

    def hook(self, pc, took):
        R, p, nx = self.bR, self.py.registers, self.nx
        for i in range(len(R)):
            if i != TS:
                p[i] = R[i]
        nx.set_speed(self.speed)
        nx.real, nx.t_last, nx.events[:] = 0.0, p[TS], []
        nx.c.clear()
        nx.sel = 0x15 if pc == ISR else nx.sel               # not-address: a register the interrupted code had selected
        if not self.go(EXITS[pc]):
            self.fail('a hook does not return', SECTION[pc])
            return False
        if nx.nr[7] & 3 != self.speed:
            self.fail('the speed is not given back', SECTION[pc])
        if nx.at != HOME6:
            self.fail('a page of the build is left in', SECTION[pc])
        if pc == ISR and nx.sel != 0x15:                     # not-address: as above
            self.fail('the selected register is not given back')
        t = int(nx.now())
        key = '  T most, ' + SECTION[pc]
        self.c[key] = max(self.c[key], t)
        if pc == ISR:
            self.c['  T of the interrupts'] += t
            if t > ISR_T:
                self.fail('the interrupt\'s work reaches into the picture', t)
        if took is not None and not self.speed:
            self.c['  T of the build\'s pieces'] += t
            self.c['  T of the original\'s pieces'] += took
            if pc != ISR and pc != FADE and abs(t - took) > (1000 if self.new else 300):     # not-address: T; the first of a room brings the colours back
                self.fail('a figure or a tile takes another time', SECTION[pc], t, took)
        if any(k.endswith('!') for k in nx.c):
            self.fail('the machine: ' + [k for k in nx.c if k.endswith('!')][0][:-1], SECTION[pc])
        for i in range(len(R)):
            if i != TS:
                R[i] = p[i]
        self.c[SECTION[pc]] += 1
        return True

    # ---- pictures
    def drawn(self, pic):
        """{(x, y): (colour, what)} of a picture, laid out here from the original's own tile."""
        key = (pic, self.level)
        if key not in self.want:
            step = lambda a: hue(max(0, (a & 7) - self.level)) if self.level else hue(a)
            ink = {p: step(a) for p, a in ink_of(self.tiles[pic]).items()}
            solid = lookcheck.filled(ink)
            out = dict.fromkeys(((x + dx, y + dy) for x, y in solid for dx, dy in lookcheck.NEAR4), (0, OUTLINE))
            out.update(dict.fromkeys(solid, (0, INSIDE)))
            out.update({p: (v, BODY) for p, v in ink.items()})
            self.want[key] = out
        return self.want[key]

    def look(self, pc):
        """Every sprite as it has to be."""
        nx = self.nx
        x0, x1, y0, y1 = WINDOW
        for k in range(3):
            f, r = self.figs.get(k), nx.record(k)
            have = nx.figure(k)
            if not f:
                if r[0] or have:
                    self.fail('a sprite for no figure', k, SECTION[pc])
                continue
            if r != (1, f['x'], f['y'], f['gx'], f['gy'], 4 * f['pic']):
                self.fail('a figure\'s place', SECTION[pc], k, r, f)
            if pc != ISR and k != self.coming and pc != FADE:
                continue
            if pc != ISR and pc not in ROOM and pc != FADE and f['age'] == 0 and self.coming == k and not (have and self.fresh(k)):
                continue                                     # a step: written with the next interrupt
            want = {(x + f['x'], y + f['y']): v for (x, y), v in self.drawn(f['pic']).items()
                    if x0 <= x + f['x'] <= x1 and y0 <= y + f['y'] <= y1}
            if {p: v[0] for p, v in have.items()} != {p: v[0] for p, v in want.items()}:
                self.fail('a figure\'s dots or colours', SECTION[pc], k, NAMES[f['pic']], f['x'], f['y'], len(have), len(want), self.level)
            self.c['figure dots compared'] += len(have)

    def fresh(self, k):
        """Its sprites were written in this hook."""
        return any(e[0] == 'a' and 4 * k <= e[1] < 4 * k + 4 for e in self.nx.events)

    def moved(self, k):
        """A figure's sprites, where they go."""
        f = self.figs[k]
        fig = self.nx.figure(k, clip=False)
        if not fig:
            return {}
        a = self.nx.attrs[4 * k]                              # its corner on the screen
        dx, dy = f['gx'] - 8 - (a[0] - 32), f['gy'] - 8 - (a[1] - 32)
        return {(x + dx, y + dy): v for (x, y), v in fig.items()}

    def looks(self, k):
        """The original has just drawn figure k: its own dots on its own screen against the pattern the build shows."""
        f = self.figs[k]
        i = 4 * f['pic']
        body = set()
        for q in range(4):
            slot = self.nx.pattern[128 * (i + q):128 * (i + q) + 128]
            body |= {(f['gx'] - 8 + 16 * (q & 1) + 2 * (n & 7) + j, f['gy'] - 8 + 16 * (q >> 1) + (n >> 3))
                     for n, b in enumerate(slot) for j, v in ((0, b >> 4), (1, b & 15)) if v and v not in (INSIDE, OUTLINE)}
        screen = bytes(self.om[SCREEN:SCREEN_END])
        self.own.add(self.frame, NAMES[f['pic']], body, lookcheck.lit(screen, f['gx'], f['gy'], f['gx'] + 16, f['gy'] + 16), screen=screen)

    def picture(self):
        """The whole picture, the figures where they go: the original's, but for the outlines and the black the original's tiles
        lay over the scenery round a figure."""
        np = _np()
        o, b = render(self.om), render(self.bm)
        full, free, boxes = b.copy(), np.zeros(o.shape, bool), np.zeros(o.shape, bool)
        for k in sorted(self.figs):
            f = self.figs[k]
            boxes[f['gy']:f['gy'] + 16, f['gx']:f['gx'] + 16] = True
            for (x, y), (v, what) in self.moved(k).items():
                if 0 <= x < 256 and 0 <= y < 192:
                    full[y, x], free[y, x] = v, what == OUTLINE
        for f in self.ghosts:
            boxes[f['gy']:f['gy'] + 16, f['gx']:f['gx'] + 16] = free[f['gy']:f['gy'] + 16, f['gx']:f['gx'] + 16] = True
        bad = (o != full) & ~free & ~(boxes & (o == 0))
        if bad.any():
            y, x = (int(v[0]) for v in bad.nonzero())
            self.fail('the picture is another one', int(bad.sum()), x, y, int(o[y, x]), int(full[y, x]), dict(self.figs))
        self.c['pictures compared'] += 1
        return b

    def round(self):
        """Once a pass."""
        self.same('a pass')
        self.ghosts = []
        self.c['passes'] += 1
        o = self.om
        b = self.picture()
        for k, f in self.figs.items():
            y, x, bare = f['gy'], f['gx'], self.bare.get(k)
            self.c['cells with a figure, original'] += 4
            self.c['cells checked'] += 4
            if bare is not None and (b[y:y + 16, x:x + 16] != bare).any():
                self.c['cells with a figure'] += 4
                self.fail('the build\'s own screen under a figure is not the bare scenery', k, x, y)
        there = {0} | {k for k, way in ((1, 'one_way'), (2, 'two_way')) if o[L('var.' + way)]}
        self.seen.add(self.frame, [('player', 'first', 'second')[k] for k in there],
                      [('player', 'first', 'second')[k] for k in range(3) if self.nx.figure(k)])


# ---- the replay --------------------------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """The recording on the original with the build in step. -> (Counter, examples, states)."""
    from . import rzx
    from skoolkit.simutils import from_snapshot
    from skoolkit.simulator import Simulator
    c, ex, states, total = collections.Counter(), collections.defaultdict(list), [], 0
    verify.seen, verify.own = spritecheck.Passes(), lookcheck.Own()
    for snap, rec, _raw_block in rzx.read_segments(str(rzx_path)):
        sim = from_snapshot(Simulator, snap)
        if not start_of(states):
            states.append(('start', bytes(sim.memory), list(sim.registers)))
        duo = Duo(patch, sim.memory, list(sim.registers), c, ex, verify.seen, verify.own)
        duo.keep = states if collect else None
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
    return c, dict(ex), states


def start_of(states):
    return next((s for s in states if s[0] == 'start'), None)


# ---- unit tests: hooks on captured states, whatever the recording did there -----------------------------------------------------

class Bench:
    """One captured moment at a hook, put back before every case."""

    def __init__(self, patch, states):
        first = start_of(states)
        self.d = Duo(patch, first[1], first[2])
        self.patch, self.blank = patch, {k: bytes(v) for k, v in self.d.nx.pages.items()}
        self.pats = bytes(self.d.nx.pattern)

    def reset(self, state, speed=0):
        """-> the place"""
        d, (pc, mem, regs, pages, attrs, pal) = self.d, state
        d.bm[SCREEN:] = mem[SCREEN:]
        for i, v in enumerate(regs):
            d.py.registers[i] = v
        nx = d.nx
        nx.pages = dict(self.blank)                          # the build under test; from the captured moment only what changes in play
        y = self.patch.syms
        live = [(0, y['v_glide'] - SLOT6), (y['v_level'] - SLOT6, y['v_level'] + 1 - SLOT6)]
        page = bytearray(self.blank[HOOK_PAGE])
        for a, b in live:
            page[a:b] = pages[HOOK_PAGE][a:b]
        nx.pages[HOOK_PAGE], nx.home = bytes(page), None
        nx.attrs[:] = [list(a) for a in attrs]
        nx.pal, nx._shown = dict(pal), None
        nx.set_speed(speed)
        nx.real, nx.t_last, nx.events[:] = 0.0, regs[TS], []
        return pc

    def empty(self):
        """No figure on show."""
        page = bytearray(self.d.nx.pages[HOOK_PAGE])
        for k in range(3):
            page[16 * k] = 0
        self.d.nx.pages[HOOK_PAGE] = bytes(page)
        for a in self.d.nx.attrs:
            a[3] = 0

    def ask(self, row, col, pic):
        m, sp, g = self.d.bm, self.d.py.registers[SP], where(pic)
        for a, v in ((0, row), (2, col), (4, g & 255), (5, g >> 8)):
            m[sp + a] = v

    def interrupt(self):
        """The interrupt's hook alone."""
        R, m = self.d.py.registers, self.d.bm
        keep = list(R)
        R[PC] = ISR
        ok = self.d.go(ISR_ON)
        for i, v in enumerate(keep):
            R[i] = v
        return ok

    def wrong(self, k, x, y, pic, level=0):
        """Figure k shows picture pic at x, y: -> '' or what is wrong."""
        nx, d = self.d.nx, self.d
        d.level = level
        x0, x1, y0, y1 = WINDOW
        want = {(u + x, v + y): c[0] for (u, v), c in d.drawn(pic).items() if x0 <= u + x <= x1 and y0 <= v + y <= y1}
        have = {p: v[0] for p, v in nx.figure(k).items()}
        return '' if have == want else 'figure %d, picture %d at %d, %d: %d dots, wanted %d' % (k, pic, x, y, len(have), len(want))


def unit_tests(patch, states, enough=None):
    """-> Counter: '<group> ok', '<group> FAIL!'. enough: stop after so many failures."""
    c, rnd = collections.Counter(), random.Random(2017)
    unit_tests.ex = []
    if len(states) < 2:
        return c
    q = Bench(patch, states)
    d, nx = q.d, q.d.nx
    hooks = [s for s in states if s[0] != 'start']

    def note(group, why):
        c[group + (' FAIL!' if why else ' ok')] += 1
        if why and len(unit_tests.ex) < 6:
            unit_tests.ex.append('%s: %s' % (group, str(why)[:200]))
        return enough and sum(v for k, v in c.items() if k.endswith('!')) >= enough

    who = {k: next((s for s in hooks if WHO.get(s[0]) == k), None) for k in range(3)}
    for k, s in who.items():
        if not s:
            note('a state of each figure', 'none of figure %d' % k)
            continue
        for i in range(60):                                  # new, anywhere in the room, its edges too, at every speed
            pic = rnd.randrange(4) if not k else 4 + i % 6
            row, col = (4, 18, rnd.randrange(4, 19))[i % 3], (6, 24, rnd.randrange(6, 25))[i // 3 % 3]      # not-address: the room's cells
            pc = q.reset(s, i % 4)
            q.empty()
            q.ask(row, col, pic)
            why = [] if d.go(EXITS[pc]) else ['no return']
            if nx.nr[7] & 3 != i % 4:
                why.append('speed %d for %d' % (nx.nr[7] & 3, i % 4))
            w = q.wrong(k, 8 * col, 8 * row, pic)
            if note('a new figure', why + [w] * bool(w)):
                return c
            dy, dx = ((0, 1), (0, -1), (1, 0), (-1, 0))[i % 4]      # a step of a cell, sometimes cut short by the next
            many = 2 if i % 5 == 0 else 4
            for turn in range(2):
                a, b = (row, col) if not turn else (row + dy, col + dx)
                for j, v in enumerate(s[2]):
                    d.py.registers[j] = v
                q.ask(row + (turn + 1) * dy, col + (turn + 1) * dx, pic)
                d.go(EXITS[pc])
                for n in range(1, many + 1):
                    q.interrupt()
                    w = q.wrong(k, 8 * b + (2 * n if patch.glide else 8) * dx, 8 * a + (2 * n if patch.glide else 8) * dy, pic)
                    if note('steps, frame by frame', w):
                        return c
    for s in hooks:                                          # an interrupt at any instruction of a hook
        pc = q.reset(s)
        length = d.go(EXITS[pc])
        q.interrupt()
        R = d.py.registers
        base, mem = [R[i] for i in CMP if i != R_], bytes(d.bm)
        sp = R[SP]                                           # R is not asked: it lacks the interrupt's fetches, and nothing reads it
        for speed in (0, 3):
            for at in sorted({0, 1, 2, 3, length - 2, length - 1} | {rnd.randrange(length) for _ in range(14)}):
                q.reset(s, speed)
                nx.sel = 0x15                                # not-address: a register's number
                why = [] if d.go(EXITS[pc], at=at) else ['no return']
                if [R[i] for i in CMP if i != R_] != base:
                    why.append('registers')
                if d.bm[SCREEN:hwaddr.SYSVARS] != mem[SCREEN:hwaddr.SYSVARS] or d.bm[sp:0x10000] != mem[sp:0x10000]:     # not-address: the end
                    why.append('memory')
                if nx.nr[7] & 3 != speed or nx.at != HOME6:
                    why.append('speed or page')
                nx.set_speed(0)
                on = [nx.record(k) for k in range(3)]
                q.interrupt()
                q.interrupt()
                for k in range(3):
                    r = nx.record(k)
                    if bool(on[k][0]) != bool(nx.figure(k)):
                        why.append('figure %d: record %s, sprites %d' % (k, r, len(nx.figure(k))))
                    elif r[0] and pc != FADE:
                        w = q.wrong(k, r[1], r[2], r[5] // 4)
                        why += [w] * bool(w)
                if note('an interrupt inside a hook', why):
                    return c
    s = next((s for s in hooks if s[0] == FADE), None)
    if not s:
        note('fades', 'no state of a fade')
    else:
        for k in range(3):                                   # the figures' colours through a fade, gone by its eighth step
            for i in range(6):
                pc = q.reset(who[k] or s)
                q.empty()
                pic = i % 4 if not k else 4 + i
                q.ask(8 + i, 10 + i, pic)
                d.go(EXITS[pc])
                keep = [list(a) for a in nx.attrs], {n: bytes(v) for n, v in nx.pages.items()}
                for left in range(16, 0, -1):                # not-address: a fade's steps
                    if left == 16:
                        q.reset(s)
                        nx.attrs[:], nx.pages = [list(a) for a in keep[0]], keep[1]
                    for j, v in enumerate(s[2]):
                        d.py.registers[j] = v
                    d.py.registers[hooklib.B] = left
                    d.go(EXITS[FADE])
                    step = 17 - left
                    w = q.wrong(k, 8 * (10 + i), 8 * (8 + i), pic, step) if step < 8 else 'still there' if nx.figure(k) else ''
                    if note('fades', w):
                        return c
    return c


# ---- what the recording does not show ------------------------------------------------------------------------------------------

NROOMS = 42                                          # not-address: rooms of the map


def scenes(patch, start, only=None, frames=100):
    """Both games in step with made-up keys, as in verify(): a life lost in every room (the game then draws that room again), and
    the last life lost: the fade with figures on show, the end, a new game. -> (Counter, examples)."""
    c, ex, own = collections.Counter(), collections.defaultdict(list), lookcheck.Own()
    jobs = [('room', r) for r in range(NROOMS)] + [('last life', r) for r in (3, 12, 24)]
    for n, (kind, room) in enumerate(jobs):
        if only is not None and n not in only:
            continue
        duo = Duo(patch, start[1], start[2], c, ex, own=own)
        rnd = random.Random(n)
        var = lambda name, v: {L('var.' + name): v}
        for part in range(1 if kind == 'room' else 2):
            duo.force = ({**var('room', room), **var('lives', 2 if part else 4)}, L('player.hit'))
            if kind == 'last life' and part:
                duo.force = (var('lives', 1), L('player.hit'))
            long = frames if not part else 330
            for f in range(long + 400):
                if f % 6 == 0:
                    duo.ot.held = {'SPACE'} if part and f > 200 and f % 24 == 0 else {rnd.choice('OPQA')} if duo.force is None else {'SPACE'} if f % 12 else set()
                duo.run_frame(17000)                         # not-address: instructions, about a frame
                if duo.lost or f >= long and not duo.force:
                    break
            if duo.force:
                duo.fail('the scene never began', kind, room)
            c['creatures on show'] += sum(k > 0 for k in duo.figs)
        c['scenes: ' + kind] += 1
    c['looks wrong!'] += len(own.wrong)
    return +c, dict(ex)


# ---- broken builds that the checks must catch ----------------------------------------------------------------------------------

def _hooks(patch, sym, old, new):
    q, page = copy.copy(patch), bytearray(patch.hook_page)
    at = page.index(old, patch.syms[sym] - SLOT6)
    if at > patch.syms[sym] - SLOT6 + 200:                           # not-address: a routine's length
        raise ValueError('%s: the bytes to break are not there' % sym)
    page[at:at + len(old)] = new
    q.hook_page = bytes(page)
    return q


def _rom(patch, sym, old, new):
    q, page = copy.copy(patch), bytearray(patch.page)
    at = page.index(old, patch.syms[sym] - PAGE)
    page[at:at + len(old)] = new
    q.page = bytes(page)
    return q


def _without(patch, *addrs):
    q = copy.copy(patch)
    q.sites = [s if s[0] not in addrs else (s[0], s[1], s[1]) for s in patch.sites]
    return q


def _shifted(patch):
    q = copy.copy(patch)
    q.patterns = lambda tiles: bytes(128) + patch.patterns(tiles)[:-128]
    return q


def negative_patches(patch):
    y = patch.syms
    return [('the player still drawn by the game', _without(patch, *PLAYER)),
            ('a creature still drawn by the game', _without(patch, *ONE)),
            ('a room\'s tiles leave the sprites on', _without(patch, *ROOM)),
            ('the fade leaves the figures their colours', _without(patch, FADE)),
            ('the figures stay on when the fade is done', _hooks(patch, 'p_fade', b'\xFE\x08', b'\xFE\x20')),
            ('a step one dot short', _hooks(patch, 'toward', b'\xC6\x02', b'\xC6\x01')),
            ('every pattern one place on', _shifted(patch)),
            ('a sprite not cleared', _hooks(patch, 'hide', b'\x06\x04', b'\x06\x03')),
            ('a new figure waits for the next interrupt', _hooks(patch, 'place', b'\xCD' + y['show'].to_bytes(2, 'little'), b'\0\0\0')),
            ('the colours of the last fade left', _hooks(patch, 'place', b'\xC4' + y['colours'].to_bytes(2, 'little'), b'\0\0\0')),
            ('the time of a figure not given back', _rom(patch, 'e_tile', b'\x43\x10\xFE', b'\x43\x00\x00')),
            ('28 MHz left on', _rom(patch, 'e_tile', b'\xED\x92\x07', b'\xED\x92\x02')),
            ('the interrupt gives back another page', _rom(patch, 'e_isr', b'\xED\x92\x56', b'\xED\x92\x52')),
            ('the selected register lost', _rom(patch, 'e_isr', b'\x01\x3B\x24\xED\x79\xD1', b'\x01\x3B\x24\x00\x00\xD1')),
            ('R not handed back', _rom(patch, 'e_isr', b'\xC6\x70', b'\xC6\x71')),
            ('a register other than the game\'s', _rom(patch, 'e_tile', b'\x01\xEC\x00', b'\x01\xED\x00'))]


QUICK = 1300                                         # not-address: frames of the recording a broken build is given


def _judge(job):
    """One piece of the verify in a process of its own."""
    what, arg, states, rzx_path = job
    patch = Patch()
    if what == 'scenes':
        return scenes(patch, start_of(states), only=arg)
    if what == 'whole steps':
        patch = Patch(glide=False)
        c, ex = scenes(patch, start_of(states), only=arg)
        c.update(unit_tests(patch, states))
        return c, dict(ex, **{'unit': unit_tests.ex})
    name, q = negative_patches(patch)[arg]
    bad = [k for k in unit_tests(q, states, enough=1) if k.endswith('!')]
    bad = bad or [k for k in scenes(q, start_of(states), only=(42,), frames=30)[0] if k.endswith('!')]
    bad = bad or [k for k in verify(q, rzx_path, stop=QUICK)[0] if k.endswith('!')]
    return name, bad


# ---- auto ----------------------------------------------------------------------------------------------------------------------

def auto(a, z80, name, out, say):
    import concurrent.futures.process
    say('Game      : %s' % name)
    say('Engine    : %s (the figures\' tiles are not drawn; sprites that glide from step to step show them)' % GAME)
    ok, patch = build(z80, out, name, say)
    say(tailplace.line(patch.tail_place))
    say('Colours   : the game\'s own, each colour cell of a figure as it is drawn; outline black')
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        c, ex, states = verify(patch, r, stop=quick, collect=1)
        seen, own = verify.seen, verify.own
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['passes'] or not c['figure dots compared'] or not c['pictures compared']:
            fails['no figure compared: nothing verified'] = 1
        text = spritecheck.report(runchecks.RUN, seen)
        looks = lookcheck.own(runchecks.RUN, own, source='screen')
        if seen.without or own.wrong or not own.figures:
            fails['a figure is not shown as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        if not u:
            fails['no unit case ran'] = 1
        rooms = list(range(NROOMS))
        jobs = [('scenes', rooms[i::4] + [42 + i] * (i < 3), states, str(r)) for i in range(4)] + [('whole steps', [5, 20, 43], states, str(r))]
        many = len(negative_patches(patch))
        jobs += [('negative', i, states, str(r)) for i in range(many)]
        try:
            with concurrent.futures.ProcessPoolExecutor(min(6, os.cpu_count() or 1)) as pool:
                done = list(pool.map(_judge, jobs))
        except (concurrent.futures.process.BrokenProcessPool, OSError):      # no process of its own to be had: one after the other
            done = [_judge(j) for j in jobs]
        n, nex = collections.Counter(), {}
        for (what, *_x), (d, e) in zip(jobs[:5], done[:5]):
            if what == 'scenes':
                n.update({k: v for k, v in d.items() if not k.startswith('  T most')})
            fails.update({'%s: %s' % (what, k): v for k, v in d.items() if k.endswith('!')})
            nex.update({'%s: %s' % (what, k): v for k, v in e.items() if v})
        if n['scenes: room'] != NROOMS or n['scenes: last life'] != 3 or n['steps of a fade'] < 48:
            fails['the scenes did not come to their ends'] = 1
        caught = {nm: bool(bad) for nm, bad in done[5:]}
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        vis = c['cells checked'], c['cells with a figure'], c['cells with a figure, original']
        if visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') == 'fail':
            fails['visible colour cells'] = 1
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d figure dots, %d whole pictures -> %s' % (
            os.path.basename(str(r)), c['frames'], c['passes'], c['figure dots compared'], c['pictures compared'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            ' + text)
        say('            ' + looks)
        say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
        say('Scenes    : all %d rooms, 3 games lost, %d frames; %d creatures on show; %d whole pictures' % (
            n['scenes: room'], n['interrupts'], n['creatures on show'], n['pictures compared']))
        for nm, bad in done[5:]:
            say('Negative  : %s -> %s' % (nm, 'caught (%s)' % bad[0] if bad else 'MISSED'))
        say('Negative  : %d of %d caught' % (len(caught) - len(missed), len(caught)))
        say('Visible   : cells checked %d; with a figure %d; original %d' % vis)
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'passes', 'figure dots compared', 'pictures compared'):
                say('            %s: %d' % (k.strip(), c[k]))
        for k, v in list(ex.items()) + list(nex.items()) + [('unit', x) for x in getattr(unit_tests, 'ex', [])]:
            say('            %s: %s' % (k, str(v)[:300]))
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
