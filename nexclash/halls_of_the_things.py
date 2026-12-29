"""Halls of the Things (Crystal Computing 1983, 48K): every figure of the maze as a hardware sprite over the game's own screen.
Facts and design: games/halls_of_the_things.md; hooks: asm/halls_of_the_things_hooks.asm; the game's places:
docs/sites/halls_of_the_things.json (no game address stands in this module).

One routine of the game puts up every cell (A = code, H = row, L = column), straight on the screen. The build jumps from it to the
same routine in free memory; for a figure code it leaves the cell's eight bytes empty, writes the cell's colour as the game does and
shows a ready-made 16 x 16 picture there. Sprites belong to cells, so the game's own order of plots is the order on the screen.
The pictures are made here from the game's own graphics: 1 body, 2 inside, 3 the outline, 4-15 free for painting. Each kind has its
own sixteen colours; a ninth sixteen is all white, for the game's own white mode. The player is two cells: one outline round both.

Verify: the hooks run on their own simulator from the recording's registers at every call, and the screen that they leave plus the
sprites' body dots must equal the original's screen at the end of every frame; at a sample of the calls the original and the build
run from one copy of the whole memory and are compared byte for byte."""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

GAME = 'halls_of_the_things'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
PG_PAT = 28                     # not-address: the asm's page of the patterns
PAT = 128                       # not-address: bytes of a 16 x 16 pattern of 4 bits
ROWS, COLS = 24, 32             # not-address: the window's cells
SCREEN_BYTES = 6912             # not-address: pixels and colours
MARGIN = 31                     # not-address: a sprite's x, y less 8 x the cell: 32, less the picture's margin

PLOT = S('plotter.entry')
CLEARS = (S('local.clear.game'), S('local.clear.text'), S('local.clear.image'))
CLEAR_LEN = 14                  # not-address: LD HL / LD DE / LD BC / LD (HL) / LDIR / RET
PLOT_LEN = 0x52                 # not-address: bytes of the plotter
TABLE, V_WHITE, ROW_TAB = S('local.table.attr'), S('local.var.white'), S('local.table.rows')
INTERIORS = (PLOT + 1, PLOT + 2)
CMP = tuple(i for i in range(15) if i != 12) + (15, 16, 17, 18, 19, 20, 21, 22, 23)        # registers with R; SP, T apart

KINDS = ('arrow', 'spark', 'fireball', 'player', 'thing', 'heap', 'flames', 'swing')
CODES = {'arrow': (0xA0, 0xA1), 'spark': (0xA2, 0xA3), 'fireball': (0xA4, 0xA5, 0xA6, 0xA7),
         'player': tuple(range(0xA8, 0xB0)), 'thing': tuple(range(0xD0, 0xD6)) + (0xD7,), 'heap': (0xD6,),
         'flames': (0xDE, 0xDF, 0xE0, 0xE1, 0xE2, 0xE3), 'swing': (0xE4, 0xE5, 0xE6, 0xE7)}
FIGURES = sorted(c for v in CODES.values() for c in v)
KIND_OF = {c: k for k, v in CODES.items() for c in v}
NUMBER = {c: i + 1 for i, c in enumerate(FIGURES)}          # the picture's number; its patterns are number - 1
WHITE_GROUP = len(KINDS)
BODY, INSIDE, OUTLINE = 1, 2, 3
NORMAL = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6)       # not-address: the computer's colours
BRIGHT = (0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)       # not-address: the bright ones
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF)      # not-address: entries 4-15
PLAYER_PAIRS = tuple((c, c + 1) for c in CODES['player'][::2])
T_ORIGINAL = (748, 768)         # not-address: one run of the plotter at 3.5 MHz, not white / white
R_ORIGINAL = (98, 99)


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_halls_of_the_things(snap):
    return T.accepts(snap)


def ink(attr):
    return (BRIGHT if attr & 64 else NORMAL)[attr & 7]


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def look(dots):
    """Dots with a margin of one round them -> 0 nothing, 1 body, 2 inside (what the drawing encloses), 3 outline (up, down, left, right)"""
    np = _np()
    out = np.zeros(dots.shape, bool)
    out[0], out[-1], out[:, 0], out[:, -1] = (~dots[k] for k in (0, -1, (slice(None), 0), (slice(None), -1)))
    n = 0
    while n != out.sum():
        n = out.sum()
        g = out.copy()
        g[1:] |= out[:-1]
        g[:-1] |= out[1:]
        g[:, 1:] |= out[:, :-1]
        g[:, :-1] |= out[:, 1:]
        out = g & ~dots
    solid = ~out
    edge = np.zeros_like(solid)
    edge[1:] |= solid[:-1]
    edge[:-1] |= solid[1:]
    edge[:, 1:] |= solid[:, :-1]
    edge[:, :-1] |= solid[:, 1:]
    return np.where(dots, BODY, np.where(solid, INSIDE, np.where(edge, OUTLINE, 0))).astype(np.uint8)


def cell_dots(get, code):
    np = _np()
    return np.unpackbits(np.array([[get(TABLE + 8 * code + r)] for r in range(8)], np.uint8), axis=1).astype(bool)


def pictures(get):
    """{code: its 16 x 16 pattern of roles}; the two cells of the player drawn as one figure, then cut at the cells' edge"""
    np = _np()
    out = {}
    pairs = {c: p for p in PLAYER_PAIRS for c in p}
    for code in FIGURES:
        p = np.zeros((16, 16), np.uint8)
        if code in pairs:
            a, b = pairs[code]
            joined = look(np.pad(np.vstack((cell_dots(get, a), cell_dots(get, b))), 1))
            if code == a:
                p[0:9, 0:10] = joined[0:9]
            else:
                p[1:10, 0:10] = joined[9:18]
        else:
            p[0:10, 0:10] = look(np.pad(cell_dots(get, code), 1))
        out[code] = p
    return out


def recipe(get, cmap=None, outline=True):
    """The same patterns as steps for the start-up (startpics.py): look()'s rule on the game's own cells"""
    np = _np()
    ink, gap, line = 1, 2, 4
    pairs = {c: p for p in PLAYER_PAIRS for c in p}

    def figure(q):
        q.near(ink | gap, ink | gap, line)
        q.map({ink: BODY, gap: INSIDE, line: OUTLINE if outline else 0}, 0)
    r = startpics.Recipe()
    r.dest(PG_PAT // 2)
    for code in FIGURES:
        codes = pairs.get(code, (code,))
        r.size(10, 2 + 8 * len(codes))
        for i, c in enumerate(codes):
            r.read(ink, TABLE + 8 * c, 1, 8, x=1, y=1 + 8 * i)
        gaps = [at for _n, at in startpics.closed(np.pad(np.vstack([cell_dots(get, c) for c in codes]), 1))]
        if gaps:
            r.fill(gaps, ink | gap, 0, gap)
        r.piece('figure', figure)
        top = 8 * codes.index(code)                     # the second of a pair: a cell lower on the canvas
        rows = [(1, row + 1 + top, v) for (c, row), v in (cmap or {}).items() if c == code and any(v)]
        if rows:
            r.paint(rows)
        if len(codes) > 1:                              # the other cell is no part of this pattern
            r.keep(0, 0, 10, 9) if top else r.keep(0, 9, 10, 9)
        r.cut([(0, top)])
    return r


def map_key(k):
    kind, code, row = k.split(':')
    return int(code, 16), int(row)


def pattern_bytes(get, cmap=None):
    """The patterns in the order of the picture numbers; cmap: {(code, row of the cell): eight entries, 0 = the default}"""
    pics = pictures(get)
    for (code, row), v in (cmap or {}).items():
        for i in range(8):
            if pics[code][row + 1, 1 + i] and v[i]:
                pics[code][row + 1, 1 + i] = v[i]
    return b''.join(bytes((pics[c][:, ::2] << 4 | pics[c][:, 1::2]).ravel()) for c in FIGURES)


def palette(get):
    """9 x 16 colours: each kind's own (its colour byte in the game's table), then all white"""
    out = []
    for k in KINDS:
        attrs = {get(TABLE + c) for c in CODES[k]}
        if len(attrs) != 1 or next(iter(attrs)) >> 3 & 7:
            raise ValueError('the kind %s has no one colour on black: %s' % (k, sorted(attrs)))
        out += [0, ink(attrs.pop()), 0, 0] + list(FREE)
    return bytes(out + [0, NORMAL[7], 0, 0] + [NORMAL[7]] * 12)


def hook_data(get, syms, cap=127):
    """{place: bytes} of the tables and the map in the game's free memory"""
    figtab, t2, t3, t4 = bytearray(256), bytearray(128), bytearray(128), bytearray(128)
    for c in FIGURES:
        n = NUMBER[c]
        figtab[c] = n
        for i, group in ((n, KINDS.index(KIND_OF[c])), (n + 64, WHITE_GROUP)):
            t2[i] = group << 4
            t3[i] = 0xC0 | (n - 1) >> 1
            t4[i] = 0x80 | ((n - 1) & 1) << 6
    free = bytes([cap]) + bytes(range(127, 0, -1))
    return {syms['SLOTS']: bytes(ROWS * COLS), syms['FIGTAB']: bytes(figtab), syms['TAB2']: bytes(t2), syms['TAB3']: bytes(t3),
            syms['TAB4']: bytes(t4), syms['FREE']: free}


class Plain(tailplace.PlainAltrom):
    """The plain build. The game reads ROM bytes up to 0x3AFF to build its mazes, so the converter's register block and the kept
    tail bytes stand high in the ROM's free end, not at its start"""
    ORG = 0x3C80        # not-address: a place in the ROM's 0xFF block, above every byte the game reads

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)


class Patch(Plain):
    """The build: the plain build's Sinclair ROM (the game reads it), the hooks and their tables in free game memory, the patterns"""
    name = 'Halls of the Things figures -> hardware sprites (ready-made pictures; the cell under each left black)'

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), cap=127):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: places left as the game's; cap: sprites free"""
        Plain.__init__(self)
        self.prof, self.cmap, self.poke, self.cap = prof or load_profile(), cmap, dict(poke or {}), cap
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.code, self.setup = bytes.fromhex(h['code']), bytes.fromhex(h['setup'])
        self.setup_call = self.syms['SETUP_ORG']
        y = self.syms
        self.new_sites = [(PLOT, T.expected('plotter.entry')[:3], b'\xc3' + y['h_plot'].to_bytes(2, 'little'))] if PLOT not in unhook else []
        self.new_sites += [(a, T.expected(n)[:3], b'\xcd' + y['h_clear'].to_bytes(2, 'little'))
                           for a, n in zip(CLEARS, ('local.clear.game', 'local.clear.text', 'local.clear.image')) if a not in unhook]
        self.sites = self.new_sites
        self.sinclair_rom = True
        self.patterns, self.hook_bytes = None, None

    def prepare(self, ram):
        get = lambda a: ram[a - RAM]                    # noqa: E731
        y = self.syms
        code = bytearray(self.code)
        for k, v in self.poke.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            code[at - y['CODE_ORG']:at - y['CODE_ORG'] + len(v)] = v
        self.hook_bytes = hook_data(get, y, self.cap)
        self.hook_bytes[y['CODE_ORG']] = bytes(code)
        self.patterns = pattern_bytes(get, self.cmap)
        self.start_pictures = recipe(get, self.cmap)
        setup = bytearray(self.setup)
        at = y['colours'] - y['SETUP_ORG']
        setup[at:at + 144] = palette(get)               # not-address: nine sixteens
        self.stub_extra = bytes(setup)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Halls of the Things patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Halls of the Things dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.prepare(ram)
        self.ram = bytes(ram)
        for at, data in self.hook_bytes.items():
            if any(ram[at - RAM:at - RAM + len(data)]):
                raise ValueError('the free memory at %04X is in use' % at)
            ram[at - RAM:at - RAM + len(data)] = data
        for a, old, new in self.new_sites:
            if bytes(ram[a - RAM:a - RAM + 3]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + 3] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        tailplace.PlainAltrom.apply(self, snap)
        self.extra_banks[PG_PAT // 2] = self.patterns.ljust(RAM, b'\0')


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/halls_of_the_things_colours.json'   # a painted colour map; none yet: the colours above
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(PG_PAT // 2,), count=len(FIGURES), body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:CODE:row of the cell (0-7); eight values 1-15 for its dots, 0 = the default'}
scenery_map = scenerypaint.ula_map


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    d = hashlib.md5()
    for c in FIGURES:
        d.update(bytes([c]) + cell_dots(peek, c).tobytes())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'halls_of_the_things-1: KIND:CODE:row', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram, p = have[5] + have[2] + have[0], Patch(cmap=cmap)
    if PG_PAT // 2 not in have or ram[PLOT - RAM:PLOT - RAM + 3] != p.new_sites[0][2]:
        raise ValueError('not a Halls of the Things sprite build of this version')
    p.prepare(ram)
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = startpics.repaint(nex, p, {PG_PAT // 2: p.patterns.ljust(RAM, b'\0')})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint): kind:CODE; the player's two cells are one figure."""
    _build_of(nex)
    out, pairs = {}, dict(PLAYER_PAIRS)
    for c in FIGURES:
        if c in pairs:
            out['player:%02X' % c] = ('at', [(0, 0, NUMBER[c] - 1), (0, 8, NUMBER[pairs[c]] - 1)])
        elif KIND_OF[c] != 'player':
            out['%s:%02X' % (KIND_OF[c], c)] = ('at', [(0, 0, NUMBER[c] - 1)])
    return out


def build(z80, out, name, say=print):
    """The plain build and the sprite build, with their boot checks -> (ok, the sprite patch)"""
    import copy
    from . import z80tonex as zt
    good, patch = True, None
    for label, tail, patch in (('Plain', '', Plain()), ('Sprites', '_sprites', Patch(cmap=colour_map()))):
        patch.sinclair_rom = True
        path = os.path.join(out, name + tail + '.nex')
        zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        bad = tailplace.boot_check(path, z80, copy.deepcopy(patch)) + tailplace.boot_check(path, z80, copy.deepcopy(patch), nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), md5, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        say(tailplace.line(patch.tail_place))
        good = good and not bad
        if label == 'Sprites':
            same, told = startpics.line(path)
            say(told)
            good = good and same
            no_outline(out, name, path, recipe(lambda a: patch.ram[a - RAM], patch.cmap, False), say)
    return good, patch


def no_outline(out, name, path, plain, say):
    """The NXC option without outlines, by a recipe too (figpaint's own route would put the pictures into the file)"""
    with open(path, 'rb') as f:
        nex = f.read()
    off = name + '_nooutline.nex'
    with open(os.path.join(out, off), 'wb') as f:
        f.write(startpics.respell(nex, plain))
    same, told = startpics.line(os.path.join(out, off))
    say(told)
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'loading': None, 'plain': name + '.nex', 'toggles': figoutline.toggle(off)}, f, indent=1)
    if not same:
        raise ValueError('%s: the recipe on the Next differs' % off)


# ---- the verifier -----------------------------------------------------------------------------------------------------------

class Ports:
    """The sprite hardware as the hooks' OUTs see it: the slot port, the attributes with their auto-increment."""

    def __init__(self):
        self.attrs = [bytearray(5) for _ in range(128)]
        self.i = self.b = 0
        self.dirty, self.c = set(), collections.Counter()

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port == 0x303B:                  # not-address: the slot port
            self.i, self.b = value & 127, 0
        elif port & 255 == 0x57:            # not-address: the attribute port
            a = self.attrs[self.i]
            a[self.b] = value
            self.dirty.add(self.i)
            self.b += 1
            if self.b == 4 and not a[3] & 0x40:
                a[4], self.b = 0, 5
            if self.b == 5:
                self.i, self.b = (self.i + 1) & 127, 0
        else:
            self.c['a write to an unknown port!'] += 1


class Checker:
    """The build's hooks on their own machine, fed from any source of states: a recording or made-up ones."""

    def __init__(self, patch, sample=997, first=40):
        from skoolkit import CSimulator
        from .build import rom48
        np = _np()
        if patch.patterns is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        self.patch, self.y = patch, patch.syms
        self.sim = CSimulator(bytearray(0x10000), config={'fast_djnz': False, 'fast_ldir': False})       # not-address: 64K
        self.ports = Ports()
        self.sim.set_tracer(self.ports)
        self.m = self.sim.memory
        self.rom = bytes(rom48())
        self.m[:RAM] = self.rom
        self.sample, self.first = sample, first
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.kinds = collections.Counter()
        self.pics = {}
        data = np.frombuffer(patch.patterns, np.uint8).reshape(len(FIGURES), 16, 8)
        self.roles = np.stack((data >> 4, data & 15), 3).reshape(len(FIGURES), 16, 16)
        self.pal = palette(lambda a: patch.ram[a - RAM])
        self.figs = {}              # (row, column) -> (code, white) as the ORIGINAL plotted it
        self.where = {}             # sprite number -> (row, column) as the build shows it
        self.cells = {}             # (row, column) -> sprite number
        self.view = None            # what the build's screen plus its sprites' body dots show
        self.screen = None          # the build's own screen
        self.frame = 0
        self.last = None
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.white_seen = 0

    def begin(self, mem):
        """The start: the snapshot's screen and the game's static tables"""
        self.m[RAM:] = mem[RAM:]
        self.screen = bytearray(mem[hwaddr.SCREEN:hwaddr.SCREEN + SCREEN_BYTES])
        self.view = bytearray(self.screen)
        for at, data in self.patch.hook_bytes.items():
            self.m[at:at + len(data)] = data
        for a, _old, new in self.patch.new_sites:
            self.m[a:a + 3] = new

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def run(self, R, start, stop):
        """The patched code from the registers R -> the registers after it"""
        s = self.sim
        for i in range(29):
            s.registers[i] = R[i] if i < len(R) else 0
        s.run(start, stop)
        return [s.registers[i] for i in range(29)]

    def cell_at(self, h, l):
        return [(h & 0x18) << 8 | (h & 7) << 5 | l | r << 8 for r in range(8)]

    def body(self, n):
        """(the sprite n's body dots in its cell as 8 bytes, its colour) or None when it is not on show"""
        np = _np()
        a = self.ports.attrs[n]
        if not a[3] & 0x80:
            return None
        p = (a[3] & 63) * 2 + (a[4] >> 6 & 1)
        if p >= len(FIGURES):
            self.fail('a pattern with no picture', (n, p))
            return None
        d = self.roles[p][1:9, 1:9] == BODY
        return np.packbits(d, axis=1)[:, 0].tobytes(), self.pal[(a[2] & 0xF0) + BODY]

    def place(self, n):
        a = self.ports.attrs[n]
        x, y = a[0] + 256 * (a[2] & 1) - MARGIN, a[1] - MARGIN
        if x % 8 or y % 8 or not (0 <= x < 256 and 0 <= y < 192) or a[2] & 0x0E:
            self.fail('a sprite off the cells', (n, x, y, a[2]))
            return None
        return y // 8, x // 8

    def settle(self):
        """Where the changed sprites stand now"""
        for n in self.ports.dirty:
            old = self.where.pop(n, None)
            if old is not None and self.cells.get(old) == n:
                del self.cells[old]
        for n in self.ports.dirty:
            if self.ports.attrs[n][3] & 0x80:
                at = self.place(n)
                if at is None:
                    continue
                if at in self.cells:
                    self.fail('two sprites on one cell', (at, n, self.cells[at]))
                self.where[n], self.cells[at] = at, n

    def show(self, h, l):
        """The view's cell again from the build's screen and its sprite"""
        rows = self.cell_at(h, l)
        n = self.cells.get((h, l))
        b = self.body(n) if n is not None else None
        for i, at in enumerate(rows):
            self.view[at] = self.screen[at] | (b[0][i] if b else 0)
        at = SCREEN_BYTES - ROWS * COLS + h * COLS + l
        self.view[at] = self.screen[at]

    def plot(self, R, mem, full=None, stop=None):
        """One call of the plotter: mem = the original's 64K (or None: the hooks' machine holds what it reads)"""
        a, h, l = R[0], R[6], R[7]
        c = self.c
        white = bool(self.m[V_WHITE] if mem is None else mem[V_WHITE])
        if h >= ROWS or l >= COLS:
            return self.fail('a plot off the window', (h, l))
        self.m[V_WHITE] = 255 if white else 0
        sp = R[12]
        if mem is not None:
            self.m[sp], self.m[sp + 1] = mem[sp], mem[sp + 1]
        back = self.m[sp] | self.m[sp + 1] << 8 if stop is None else stop
        fig, had = a in NUMBER, (h, l) in self.cells
        path = ('figure, slot kept' if had else 'figure, new slot') if fig else ('plain over a figure' if had else 'plain cell')
        key = (path, white)
        self.kinds[key] += 1
        c['plots'] += 1
        full = full if full is not None else self.kinds[key] <= self.first or not c['plots'] % self.sample
        rows = self.cell_at(h, l)
        attr_at = SCREEN_BYTES - ROWS * COLS + h * COLS + l
        for at in rows + [attr_at]:
            self.m[hwaddr.SCREEN + at] = self.screen[at]
        if full and mem is not None:
            self.compare(R, mem, back, path, white)
        else:
            self.ports.dirty.clear()
            R2 = self.run(R, PLOT, back)
            self.after(R, R2, path, white, a)
        for at in rows + [attr_at]:
            self.screen[at] = self.m[hwaddr.SCREEN + at]
        self.settle()
        if fig and c['sprites full'] < 1:
            self.figs[h, l] = a, white
            n = self.cells.get((h, l))
            if n is None:
                if len(self.where) >= self.patch.cap:
                    c['plots with no sprite left'] += 1
                else:
                    self.fail('a figure without its sprite', (h, l, '%02X' % a))
            else:
                got = (self.ports.attrs[n][3] & 63) * 2 + (self.ports.attrs[n][4] >> 6 & 1)
                want = WHITE_GROUP if white else KINDS.index(KIND_OF[a])
                if got != NUMBER[a] - 1 or self.ports.attrs[n][2] >> 4 != want:
                    self.fail('a sprite of another picture or colour', (h, l, '%02X' % a, got, self.ports.attrs[n][2] >> 4))
                attr = 7 if white else (mem if mem is not None else self.m)[TABLE + a]       # not-address: the white mode's colour
                if self.pal[16 * want + BODY] != ink(attr):
                    self.fail('a colour that is not the game\'s', (h, l, '%02X' % a))
                if any(self.screen[at] for at in rows):
                    self.fail('dots left under a sprite', (h, l, '%02X' % a))
        else:
            self.figs.pop((h, l), None)
            if (h, l) in self.cells:
                self.fail('a sprite left on a cell with no figure', (h, l, '%02X' % a))
        self.show(h, l)
        self.last = (h, l)

    def after(self, R, R2, path, white, a):
        """Registers and R as the original leaves them, from what the original does: it keeps every one; R grows by a known number"""
        want = list(R)
        want[12] = R[12] + 2
        want[15] = R[15] & 0x80 | (R[15] + R_ORIGINAL[white]) & 0x7F
        d = [(i, want[i], R2[i]) for i in CMP + (12,) if i != 15 and want[i] != R2[i]]
        if d:
            self.fail('registers differ', (path, d))
        if want[15] != R2[15]:
            self.fail('R differs', (path, white, (R2[15] - want[15]) & 127))
        t = R2[25] - R[25]
        self.c['T original'] += T_ORIGINAL[white]
        self.c['T build'] += t
        self.c['T of ' + path] = t
        self.c['T extra ' + path] += t - T_ORIGINAL[white]

    def compare(self, R, mem, back, path, white):
        """The original and the build from one copy of the whole memory"""
        from skoolkit import CSimulator
        o = CSimulator(bytearray(self.rom) + bytearray(mem[RAM:]), config={'fast_djnz': False, 'fast_ldir': False})
        for i in range(29):
            o.registers[i] = R[i] if i < len(R) else 0
        o.run(PLOT, back)
        ro = [o.registers[i] for i in range(29)]
        game = bytearray(self.m[RAM:])
        y = self.y
        lo, hi = y['CODE_ORG'] - RAM, y['FREE'] + 128 - RAM
        self.m[RAM:] = mem[RAM:]
        for at, data in self.patch.hook_bytes.items():
            self.m[at:at + len(data)] = game[at - RAM:at - RAM + len(data)]
        self.m[y['v_code']] = 0
        for a_, _old, new in self.patch.new_sites:
            self.m[a_:a_ + 3] = new
        for at in range(SCREEN_BYTES):
            self.m[hwaddr.SCREEN + at] = self.screen[at]
        self.ports.dirty.clear()
        R2 = self.run(R, PLOT, back)
        self.after(R, R2, path, white, R[0])
        d = [(i, ro[i], R2[i]) for i in CMP + (12,) if ro[i] != R2[i]]
        if d:
            self.fail('registers differ from the original\'s run', (path, d))
        if ro[25] - R[25] != T_ORIGINAL[white]:
            self.fail('the original\'s time is not the figure used', (path, ro[25] - R[25]))
        a, b = bytearray(o.memory[RAM:]), bytearray(self.m[RAM:])
        if any(a[lo:hi]):
            self.fail('the original writes the memory the hooks use', (path,))
        b[lo:hi] = a[lo:hi]
        for a_, old, _new in self.patch.new_sites:
            b[a_ - RAM:a_ - RAM + 3] = a[a_ - RAM:a_ - RAM + 3]
        top = R[12] - RAM
        a[top - 32:top] = b[top - 32:top]                    # not-address: bytes below the stack
        cell = self.cell_at(R[6], R[7]) + [SCREEN_BYTES - ROWS * COLS + R[6] * COLS + R[7]]
        no_room = len(self.where) >= self.patch.cap and (R[6], R[7]) not in self.cells
        for at in range(SCREEN_BYTES):                       # the screen: the build's own, checked frame by frame
            k = hwaddr.SCREEN - RAM + at
            if at in cell:
                want = 0 if R[0] in NUMBER and not no_room and at < SCREEN_BYTES - ROWS * COLS else a[k]
                if b[k] != want:
                    self.fail('the cell is not the original\'s', (path, at))
            elif b[k] != self.screen[at]:
                self.fail('the screen is written outside the cell', (path, at))
            a[k] = b[k]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (path, len(where), ['%04X' % (i + RAM) for i in where[:6]]))
        self.c['calls compared byte for byte'] += 1

    def clear(self, pc, R, mem):
        """A screen clear: LD HL,the screen replaced by a CALL"""
        c = self.c
        c['screen clears'] += 1
        sp = R[12]
        self.ports.dirty.clear()
        R2 = self.run(R, pc, pc + 3)
        want = list(R)
        want[6], want[7] = hwaddr.SCREEN >> 8, hwaddr.SCREEN & 255
        want[15] = R[15] & 0x80 | (R[15] + 1) & 0x7F
        d = [(i, want[i], R2[i]) for i in CMP + (12,) if want[i] != R2[i]]
        if d:
            self.fail('a clear changes registers or R', (d,))
        self.c['T clear build'] += R2[25] - R[25]
        del sp
        self.screen = bytearray(SCREEN_BYTES)          # the original's LDIR follows
        self.view = bytearray(SCREEN_BYTES)
        self.figs.clear()
        self.settle()
        if self.cells:
            self.fail('sprites on show after a clear', (len(self.cells),))
        y = self.y
        if any(self.m[y['SLOTS']:y['SLOTS'] + ROWS * COLS]):
            self.fail('the sprite map is not empty after a clear')
        if bytes(self.m[y['FREE']:y['FREE'] + 128]) != bytes([127]) + bytes(range(127, 0, -1)):
            self.fail('not every sprite number is free after a clear')
        self.last = None

    def on_pc(self, pc, sim):
        if self.screen is None:
            self.begin(bytes(sim.memory))
        R = list(sim.registers)
        if len(R) < 29:
            R += [0] * (29 - len(R))
        if R[26] if len(R) > 26 else 0:
            self.c['calls with interrupts on'] += 1
        if pc == PLOT:
            key_n = self.kinds
            need = self.c['plots'] < 200 or not (self.c['plots'] + 1) % self.sample or R[0] in NUMBER and sum(key_n.values()) < 3000
            self.plot(R, bytes(sim.memory) if need else _Lazy(sim.memory), full=need)
        else:
            self.clear(pc, R, None)

    def frame_end(self, sim):
        """The original's screen = the build's screen with its sprites' dots on it"""
        self.frame += 1
        if self.screen is None:
            return
        pc = sim.registers[24]
        if any(a <= pc < a + CLEAR_LEN for a in CLEARS):
            return
        self.c['frames looked at'] += 1
        orig = bytes(sim.memory[hwaddr.SCREEN:hwaddr.SCREEN + SCREEN_BYTES])
        if orig != self.view:
            diff = {i for i in range(SCREEN_BYTES) if orig[i] != self.view[i]}
            if self.last is not None and (PLOT <= pc < PLOT + PLOT_LEN):
                h, l = self.last
                diff -= set(self.cell_at(h, l)) | {SCREEN_BYTES - ROWS * COLS + h * COLS + l}
            if diff:
                self.fail('the screen with the sprites is not the original\'s', (len(diff), hex(hwaddr.SCREEN + min(diff)), hex(pc)))
        self.c['sprite dots compared'] += 64 * len(self.cells)
        self.c['most sprites'] = max(self.c['most sprites'], len(self.cells))
        if not self.frame % 64:
            self.look_frame(orig)

    def look_frame(self, orig):
        np = _np()
        cells = collections.Counter(h for h, _l in self.cells)
        self.c['most sprites on a line'] = max([self.c['most sprites on a line']] + list(cells.values()))
        have = []
        for (h, l), (a, white) in self.figs.items():
            n = self.cells.get((h, l))
            b = self.body(n) if n is not None else None
            if b:
                have.append((h, l, a))
                ds = np.unpackbits(np.frombuffer(b[0], np.uint8)[:, None], axis=1)
                o = np.unpackbits(np.frombuffer(bytes(orig[i] for i in self.cell_at(h, l)), np.uint8)[:, None], axis=1)
                if (h, l) != self.last and o.any():
                    ys, xs = np.nonzero(ds)
                    yo, xo = np.nonzero(o)
                    self.own.add(self.frame, KIND_OF[a], zip((xs + 8 * l).tolist(), (ys + 8 * h).tolist()),
                                 zip((xo + 8 * l).tolist(), (yo + 8 * h).tolist()))
        self.seen.add(self.frame, [(h, l, a) for (h, l), (a, _w) in self.figs.items()], have)
        if len(self.cells) != len(self.figs) and not self.c['plots with no sprite left']:
            self.fail('sprites and figures differ in number', (len(self.cells), len(self.figs)))

    def result(self):
        for k, v in self.ports.c.items():
            self.fail(k.rstrip('!'), (v,))
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


class _Lazy:
    """The original's memory where only the few bytes a call reads are wanted"""

    def __init__(self, memory):
        self.memory = memory

    def __getitem__(self, k):
        return self.memory[k]


PCS = (PLOT,) + CLEARS


def verify(patch, rzx_path, stop=None, collect=0, progress=None, sample=997):
    """Replay the original -> (Counter, examples); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, sample=sample)

    def frame_end(sim):
        chk.frame_end(sim)
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.result()
    for k in ('plain cell', 'plain over a figure', 'figure, new slot', 'figure, slot kept'):
        c['calls: ' + k] = chk.kinds[k, False] + chk.kinds[k, True]
    c['calls in the white mode'] = sum(v for (_k, w), v in chk.kinds.items() if w)
    return (c, ex, []) if collect else (c, ex)


def hook_times(checker):
    """The plotter calls' total 3.5 MHz T: (the original's, the build's)"""
    return checker.c['T original'], checker.c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

UNIT_EX = {}


def unit_tests(patch, states=(), enough=None):
    """Every picture at the window's corners and edges, plain and white, every path (new, kept, freed, over), a clear after each
    group, the sprite list run dry; each call compared with the original byte for byte, and the screen plus sprites after it."""
    from .build import rom48
    np = _np()
    chk = Checker(patch)
    base = bytearray(rom48()) + bytearray(patch.ram)
    orig = bytearray(base)
    for i in range(SCREEN_BYTES):
        orig[hwaddr.SCREEN + i] = 0
    chk.begin(bytes(orig))
    sp, back = hwaddr.PRINTER_BUFFER + 200, hwaddr.PRINTER_BUFFER          # not-address: a stack
    orig[sp:sp + 2] = back.to_bytes(2, 'little')
    spots = [(0, 0), (0, 31), (23, 0), (23, 31), (0, 15), (23, 15), (11, 0), (11, 31), (11, 15), (11, 16)]
    r = [0]

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough

    def plot(code, h, l, white):
        from skoolkit import CSimulator
        orig[V_WHITE] = 1 if white else 0
        r[0] += 1
        R = [0x55] * 29
        R[0], R[6], R[7], R[12], R[15], R[24], R[25], R[26] = code, h, l, sp, (r[0] * 29) & 255, PLOT, 0, 0
        R[27], R[28] = 1, 0
        o = CSimulator(bytearray(orig), config={'fast_djnz': False, 'fast_ldir': False})
        for i in range(29):
            o.registers[i] = R[i]
        o.run(PLOT, back)
        chk.plot(R, bytes(orig), full=True)
        orig[hwaddr.SCREEN:hwaddr.SCREEN + SCREEN_BYTES] = o.memory[hwaddr.SCREEN:hwaddr.SCREEN + SCREEN_BYTES]
        for i in range(SCREEN_BYTES):
            if orig[hwaddr.SCREEN + i] != chk.view[i]:
                chk.fail('the screen with the sprites is not the original\'s', ('unit', hex(code), h, l, i))
                break

    def clear():
        R = [0x55] * 29
        R[12], R[15], R[24], R[25] = sp, (r[0] * 7) & 255, CLEARS[0], 0
        for a in CLEARS:
            plot(0xA4, 3, 3, False)                     # a figure on show before each
            chk.clear(a, list(R), None)
            orig[hwaddr.SCREEN:hwaddr.SCREEN + SCREEN_BYTES] = bytes(SCREEN_BYTES)
            if full():
                return
    try:
        for white in (False, True):
            for n, code in enumerate(FIGURES):
                h, l = spots[n % len(spots)]
                plot(code, h, l, white)                                     # new
                plot(FIGURES[(n + 1) % len(FIGURES)], h, l, white)          # kept, another picture
                plot(0x20, h, l, white)                                     # not-address: freed (a space)
                plot(code, h, l, white)
                if full():
                    break
            for h, l in spots:                                              # every picture at every edge
                for code in (0xA8, 0xA9, 0xE4, 0xD6):
                    plot(code, h, l, white)
                    if full():
                        break
            clear()
            for code in (0x20, 0x9F, 0xB0, 0xD8, 0xDC, 0x41):               # not-address: scenery and text codes, held key pairs' neighbours
                plot(code, 5, 5, white)
        for code, (h, l) in zip((0xA8, 0xA9, 0xD0, 0xA4), ((5, 5), (6, 5), (5, 6), (6, 6))):     # the player's pair and neighbours
            plot(code, h, l, False)
        clear()
        for n in range(127 + 3):                                            # not-address: the sprite list run dry
            plot(0xD0 + n % 6, n // 32, n % 32, False)
            if full():
                break
        plot(0xD1, 20, 20, True)                                            # the same in the white mode
        if not chk.c['plots with no sprite left'] and not full():
            chk.c['the list never ran dry!'] += 1
        clear()
        plot(0xA8, 2, 2, False)
        clear()
    except (IndexError, ValueError, KeyError) as e:
        chk.fail('the case could not run', (repr(e),))
    del np
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    u = collections.Counter({k[:-1] + ' FAIL!': v for k, v in chk.c.items() if k.endswith('!')})
    u['unit cases'] = chk.c['plots'] + chk.c['screen clears']
    u['plots with no sprite left'] = chk.c['plots with no sprite left']
    return u


NEGATIVES = (('a clear leaves the sprites on', dict(poke={'neg_clear': b'\0\0\0'})),
             ('a freed cell stays in the map', dict(poke={('neg_free', 1): b'\x01'})),
             ('a freed sprite stays on', dict(poke={('neg_free', 3): b'\x2f'})),     # CPL for XOR A
             ('the white mode keeps the colours', dict(poke={('neg_white', 1): b'\0'})),
             ('a kept cell takes another sprite', dict(poke={'neg_kept': b'\0\0'})),
             ('R one off on a plain cell', dict(k=('K_PLAIN',))),
             ('R one off on a new figure', dict(k=('K_NEW',))),
             ('R one off on a kept figure', dict(k=('K_KEPT',))),
             ('R one off on a freed cell', dict(k=('K_FREE',))),
             ('R lost in a clear', dict(k=('K_CLEAR',))),
             ('the game\'s clear not hooked', dict(unhook=(CLEARS[0],))),
             ('the text module\'s clear not hooked', dict(unhook=(CLEARS[1],))),
             ('the image\'s clear not hooked', dict(unhook=(CLEARS[2],))),
             ('the plotter not hooked', dict(unhook=(PLOT,))))


def _k_poke(prof, name):
    """One added to the number of the R at the end of a path (the operand of its ADD A,n), wherever the asm put it"""
    y = {k: int(v, 16) for k, v in prof['hooks']['syms'].items()}
    code, at = bytes.fromhex(prof['hooks']['code']), []
    pat = bytes((0xED, 0x5F, 0x47, 0xC6, y[name]))              # LD A,R / LD B,A / ADD A,k
    i = code.find(pat)
    while i >= 0:
        at.append(i + 4)
        i = code.find(pat, i + 1)
    if not at:
        raise ValueError('no %s in the hooks' % name)
    return {('CODE_ORG', i): bytes([y[name] + 1 & 127]) for i in at}


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    out, prof = [], load_profile()
    for n, k in NEGATIVES:
        k = dict(k)
        names = k.pop('k', ())
        if names:
            k['poke'] = {}
            for name in names:
                k['poke'].update(_k_poke(prof, name))
        out.append((n, applied(Patch(**k), z80)))
    return out


# ---- auto ------------------------------------------------------------------------------------------------------------------

VIS_METHOD = 'figure cells at every 64th frame: dots of the figure on the ULA screen of the build, the original beside it'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (every figure cell of the one plotter as a ready-made sprite)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(FIGURES), len(patch.patterns) // PAT))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex = verify(patch, r, stop=quick)
        chk = verify.last
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['plots'] or not c['calls: figure, new slot'] or not c['screen clears']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, chk.seen, declared='')
        if chk.seen.without or not chk.seen.figures:
            fails['figures without a sprite'] = chk.seen.without
        looks = lookcheck.own(runchecks.RUN, chk.own)
        if chk.own.wrong or not chk.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, every picture at every edge, plain and white -> %s' % (
            u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %d plots (%s; %d white), %d clears, %d compared byte for byte; most sprites %d, in a row %d; '
            '%s -> %s' % (os.path.basename(str(r)), c['frames'], c['plots'],
                          ', '.join('%d %s' % (c['calls: ' + k], k) for k in ('plain cell', 'plain over a figure', 'figure, new slot', 'figure, slot kept')),
                          c['calls in the white mode'], c['screen clears'], c['calls compared byte for byte'], c['most sprites'],
                          c['most sprites on a line'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            T of the plotter, all calls: original %d, build %d (%.4f); a clear %d T more' % (
            c['T original'], c['T build'], c['T original'] / max(c['T build'], 1), c['T clear build'] // max(c['screen clears'], 1)))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            checked = c['sprite dots compared'] // 64
            vis = (checked, c['dots left under a sprite!'], checked)
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
            say('Visible   : figure cells %d; with dots left on the ULA %d' % vis[:2])
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
