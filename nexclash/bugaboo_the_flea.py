"""Bugaboo the Flea (Quicksilva 1983, 48K): the flea and the dragon as hardware sprites over the bare cave, the cave's scroll in one step.
Facts and design: games/bugaboo_the_flea.md; hooks: asm/bugaboo_the_flea_hooks.asm; the game's places: docs/sites/bugaboo_the_flea.json
(no game address stands in this module).

The game writes its figures straight to the screen as whole cells, only over empty cave cells, and erases them with blank cells. The
build shows each picture as sprites made from the game's own bytes (1 body, 2 inside, 3 outline; 4-15 free for painting) and walks the
game's own cell loop without the screen write. The four scroll routines are replaced: the whole move is made below the beam.

Verify: the original and the patched code from the same recorded state at every patched place: registers with R, memory, time; at every
pass of the main loop the screen the original has against the bare cave with the sprites' body dots over it.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

GAME = 'bugaboo_the_flea'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
HOOK_PAGE, PAT_PAGE = 26, 28    # not-address: the asm's PG_HOOK, PG_PAT
ROM_END = 0x3D00                # not-address: end of the 48K ROM's free bytes
ISR_AT = 0x38                   # not-address: the interrupt's place
KEY_TABLES, ROM_PART = 0x205, 0x400     # not-address: the ROM's key tables and key scan
PAT = 128                       # not-address: bytes of a 16 x 16 pattern of 4 bits
WIDE, LINES, ROWS = 256, 176, 22        # not-address: the cave's window: dots, lines, cell rows
DRAGONS, FLEAS, ENTRY = 12, 4, 37       # not-address: the asm's: sprites of each, bytes of a list
FLEA_PICS, DRAGON_PICS = 8, 6
LINE_T, FRAME_LINES, LOW = 224, 312, 176        # not-address: a raster line in T, lines a frame, the first below the cave

FLEA, DRAGON = S('local.flea.draw'), S('local.dragon.draw')
LEFT, RIGHT, UP, DOWN = (S('local.scroll.' + n) for n in ('left', 'right', 'up', 'down'))
ROOM, CLS_MENU, CLS_END, LOOP = S('local.room.draw'), S('local.cls.menu'), S('local.cls.end'), S('local.loop')
SCROLL = {LEFT: (-1, 0), RIGHT: (1, 0), UP: (0, -1), DOWN: (0, 1)}
HOOKS = ((FLEA, 't_flea', 'flea draws'), (DRAGON, 't_dragon', 'dragon draws'), (LEFT, 't_left', 'scrolls left'), (RIGHT, 't_right', 'scrolls right'),
         (UP, 't_up', 'scrolls up'), (DOWN, 't_down', 'scrolls down'), (ROOM, 't_room', 'cave draws'), (CLS_MENU, 't_cls', 'menu clears'),
         (CLS_END, 't_cls', 'end clears'))
NAMES = {a: n for a, _e, n in HOOKS}
CALLS = (ROOM, CLS_MENU, CLS_END)     # CALLs; the others are JPs at a routine's first instruction
PLACES = {FLEA: 'local.flea.draw', DRAGON: 'local.dragon.draw', LEFT: 'local.scroll.left', RIGHT: 'local.scroll.right', UP: 'local.scroll.up',
          DOWN: 'local.scroll.down', ROOM: 'local.room.draw', CLS_MENU: 'local.cls.menu', CLS_END: 'local.cls.end'}
TAIL = S('local.tail')           # zero bytes of the game the recordings never touch: the loader's start-up tail
INTERIORS = ()                  # every replaced routine is left as a whole
CMP = hooklib.CMP_R             # all but T, MEMPTR; R too

BLANK = S('local.blank')
PICS = {'flea': (S('local.pics.flea'), 32, FLEA_PICS), 'dragon': (S('local.pics.dragon'), 192, DRAGON_PICS)}   # place, bytes, pictures
SIZE = {'flea': (2, 16), 'dragon': (6, 32)}     # cells wide, lines
V = {n: S('local.var.' + n) for n in ('flea.x', 'flea.y', 'dragon.x', 'dragon.y', 'scroll.x', 'scroll.y', 'cur.col', 'cur.row', 'map.at',
                                      'tiles.lo', 'tiles.hi', 'in.play')}
DRAGON_AFTER = S('local.dragon.after')
FLEA_CAUGHT = S('local.flea.caught')

BODY, INSIDE, OUTLINE = 1, 2, 3
YELLOW = 0xB4                   # not-address: the computer's yellow, not bright: the figures' cells hold ink 6, bright 0
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF)      # not-address: entries 4-15, for painting


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_bugaboo_the_flea(snap):
    return T.accepts(snap)


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def keys():
    """[(name, kind, number)] in the order of the hooks' table"""
    return [('%s:%d' % (k, n), k, n) for k, (_a, _b, count) in PICS.items() for n in range(count)]


def dots(get, kind, n):
    """The picture as the game's cell writer puts it on the screen: flea 16 x 16 (cells clockwise), dragon 32 x 48"""
    np = _np()
    at, step, _count = PICS[kind]
    v = np.frombuffer(bytes(get(at + step * n + i) for i in range(step)), np.uint8).reshape(-1, 8)
    wide, lines = SIZE[kind]
    out = np.zeros((lines, wide * 8), bool)
    spots = ((0, 0), (0, 1), (1, 1), (1, 0)) if kind == 'flea' else tuple((r, c) for r in range(4) for c in range(6))
    for cell, (r, c) in zip(v, spots):
        out[8 * r:8 * r + 8, 8 * c:8 * c + 8] = np.unpackbits(cell[:, None], axis=1)
    return out


def look(ink_dots):
    """Dots with a margin round them -> 0 nothing, 1 body, 2 inside (what the drawing encloses), 3 outline (up, down, left, right)"""
    np = _np()
    out = np.zeros(ink_dots.shape, bool)
    out[0], out[-1], out[:, 0], out[:, -1] = (~ink_dots[k] for k in (0, -1, (slice(None), 0), (slice(None), -1)))
    n = 0
    while n != out.sum():
        n = out.sum()
        g = out.copy()
        g[1:] |= out[:-1]
        g[:-1] |= out[1:]
        g[:, 1:] |= out[:, :-1]
        g[:, :-1] |= out[:, 1:]
        out = g & ~ink_dots
    solid = ~out
    edge = np.zeros_like(solid)
    edge[1:] |= solid[:-1]
    edge[:-1] |= solid[1:]
    edge[:, 1:] |= solid[:, :-1]
    edge[:, :-1] |= solid[:, 1:]
    return np.where(ink_dots, BODY, np.where(solid, INSIDE, np.where(edge, OUTLINE, 0))).astype(np.uint8)


class Art:
    """Every picture's patterns and the hooks' table of its sprites"""

    def __init__(self, get, cmap=None):
        np = _np()
        self.patterns, self.table, self.at, self.boxes = [], bytearray(), {}, {}
        for name, kind, n in keys():
            pic = look(np.pad(dots(get, kind, n), 1))
            for (m, y, b), v in (cmap or {}).items():
                if m == name:
                    for i in range(8):
                        x = 8 * b + i - 7           # byte 0 of a line starts 7 dots left of the box
                        if 0 <= x < pic.shape[1] and pic[y, x] and v[i]:
                            pic[y, x] = v[i]
            big = np.pad(pic, ((0, 16), (0, 16)))
            spots = []
            for y in range(0, pic.shape[0], 16):
                for x in range(0, pic.shape[1], 16):
                    p = big[y:y + 16, x:x + 16]
                    if p.any():
                        spots.append((x, y, len(self.patterns)))
                        self.patterns.append(bytes((p[:, ::2] << 4 | p[:, 1::2]).ravel()))
            most = FLEAS if kind == 'flea' else DRAGONS
            if len(spots) > most or len(self.patterns) > 128:          # not-address: patterns of the first 16K
                raise ValueError('%s needs %d sprites, %d patterns so far' % (name, len(spots), len(self.patterns)))
            self.at[name] = ('at', spots)
            self.boxes[name] = pic
            self.table += bytes([len(spots)] + [b for s in spots for b in s]).ljust(ENTRY, b'\0')


def recipe(art, get, cmap=None, outline=True):
    """The same patterns as steps for the start-up (startpics.py): look()'s rule on the cell writer's own bytes"""
    np = _np()
    ink, gap, line, org = 1, 2, 4, 8                    # org: room left of the picture, for a painted map's columns

    def figure(q):
        q.near(ink | gap, ink | gap, line)
        q.map({ink: BODY, gap: INSIDE, line: OUTLINE if outline else 0}, 0)
    r = startpics.Recipe()
    r.dest(PAT_PAGE // 2)
    for name, kind, n in keys():
        at, step, _count = PICS[kind]
        wide, lines = SIZE[kind]
        r.size(org + 8 * wide + 2, org + lines + 2)
        first = at + step * n
        if kind == 'flea':                              # four cells clockwise
            for i, (row, col) in enumerate(((0, 0), (0, 1), (1, 1), (1, 0))):
                r.read(ink, first + 8 * i, 1, 8, x=org + 1 + 8 * col, y=org + 1 + 8 * row)
        else:                                           # cells row by row
            for row in range(lines // 8):
                r.read(ink, first + 8 * wide * row, wide, 8, byte=8, line=1, x=org + 1, y=org + 1 + 8 * row)
        gaps = [(org + x, org + y) for _n, (x, y) in startpics.closed(np.pad(dots(get, kind, n), 1))]
        if gaps:
            r.fill(gaps, ink | gap, 0, gap)
        r.piece('figure', figure)
        rows = [(org + 8 * b - 7, org + y, v) for (m, y, b), v in (cmap or {}).items() if m == name and any(v) and y < lines + 2
                and 8 * b - 7 < 8 * wide + 2]
        if rows:
            r.paint(rows)
        r.cut([(org + x, org + y) for x, y, _i in art.at[name][1]])
    return r


class Patch:
    name = 'Bugaboo the Flea: flea and dragon -> hardware sprites; the cave scrolls in one step'
    uses_printer_buffer = True          # the game's blank cells stand there
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = TAIL
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin

    def __init__(self, prof=None, cmap=None, poke=None, unhook=()):
        """poke: {label or place: bytes} for a broken build; unhook: places left as the game's."""
        from .build import rom48
        self.prof, self.cmap, self.poke = prof or load_profile(), cmap, dict(poke or {})
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, self.setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        self.stub_extra = self.setup
        regs = y['ROM_ORG'] + len(self.rom_code)
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, regs), (y['ROM_ORG'], regs + 20), True
        rom = rom48()
        if regs + 20 > ROM_END or any(b != 0xFF for b in rom[y['ROM_ORG']:regs + 20]):
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[y['ROM_ORG'] - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, T.expected(PLACES[a])[:3], (b'\xcd' if a in CALLS else b'\xc3') + y[e].to_bytes(2, 'little'))
                      for a, e, _n in HOOKS if a not in unhook]
        self.extra_banks, self.pages, self.art = {}, {}, None

    def set_art(self, ram):
        from .build import rom48
        y = self.syms
        self.art = art = Art(lambda a: ram[a - RAM], self.cmap)
        page = bytearray(self.code)
        if y['rom_keys'] > KEY_TABLES:
            raise ValueError('the ROM\'s key tables are overwritten')
        page[KEY_TABLES:ROM_PART] = rom48()[KEY_TABLES:ROM_PART]
        page[y['v_tab']:y['v_tab'] + len(art.table)] = art.table
        for k, v in self.poke.items():
            at = k if isinstance(k, int) else y[k]
            page[at:at + len(v)] = v
        if len(page) > PAGE:
            raise ValueError('the hooks do not fit: %d bytes' % len(page))
        data = b''.join(art.patterns).ljust(2 * PAGE, b'\0')
        self.pages = {HOOK_PAGE: bytes(page).ljust(PAGE, b'\0'), HOOK_PAGE + 1: bytes(PAGE), PAT_PAGE: data[:PAGE], PAT_PAGE + 1: data[PAGE:]}
        self.start_pictures = recipe(art, lambda a: ram[a - RAM], self.cmap)
        setup = bytearray(self.setup)
        setup[y['patterns'] - y['SETUP_ORG']] = len(art.patterns)
        at = y['colours'] - y['SETUP_ORG']
        setup[at:at + 32] = (bytes((0, YELLOW, 0, 0)) + bytes(FREE)) * 2     # body yellow; inside (the face, the wing lines) and outline black, as the cells' paper
        self.stub_extra = bytes(setup)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Bugaboo the Flea patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Bugaboo the Flea dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(ram)
        self.ram = bytes(ram)               # the game as it starts
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE)}
        for p in (HOOK_PAGE, PAT_PAGE):
            self.extra_banks[p // 2] = self.pages[p] + self.pages[p + 1]


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/bugaboo_the_flea_colours.json'     # a painted colour map; none yet: the colours above
PATTERNS = 128                                              # not-address: patterns in the pages
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(PAT_PAGE // 2,), count=PATTERNS, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:picture:line,byte of the picture\'s box (a line above and a byte to the left of it); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    kind, n, at = k.split(':')
    y, b = at.split(',')
    return kind + ':' + n, int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every picture's dots."""
    d = hashlib.md5()
    for name, kind, n in keys():
        d.update(name.encode() + dots(peek, kind, n).tobytes())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'bugaboo_the_flea-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram, p = have[5] + have[2] + have[0], Patch(cmap=cmap)
    if have.get(ALT_PAGE // 2, b'')[:PAGE] != p.page or HOOK_PAGE // 2 not in have:
        raise ValueError('not a Bugaboo the Flea sprite build of this version')
    p.set_art(ram)                      # the pictures' places are not patched
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = startpics.repaint(nex, p, {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint): flea:0-7, dragon:0-5."""
    return _build_of(nex).art.at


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


def build(z80, out, name, say=print):
    """The plain build (Sinclair's ROM as its alt ROM) and the sprite build, with their boot checks. -> (ok, patch applied)"""
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, cmap, patch = True, colour_map(), None
    plain = tailplace.PlainAltrom(keep_printer_buffer=True)
    plain.tail_addr = TAIL          # the converter's own choice, below the stack, is read by the game's first interrupt
    for label, tail, patch in (('Plain', '', plain), ('Sprites', '_sprites', Patch(cmap=cmap))):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, copy.deepcopy(patch), at) + check(path, z80, copy.deepcopy(patch), at, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
        if label == 'Sprites':
            same, told = startpics.line(path)
            say(told)
            good = good and same
            no_outline(out, name, path, recipe(patch.art, lambda a: patch.ram[a - RAM], patch.cmap, False), say)
    return good, patch


# ---- the verifier ----------------------------------------------------------------------------------------------------------

FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's
STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in
SCREEN_END = 0x1B00             # not-address: bytes of the screen


def quick_run(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


def ula_waits(mem, R, start, stop):
    """The T a 48K's ULA makes the original wait from start to stop (the clock: the state's T within its frame)"""
    from .sk import contended_simulator
    s = contended_simulator()(bytearray(mem), {})
    r, waited = s.registers, 0
    for i in range(len(R)):
        r[i] = R[i]
    r[24], r[26] = start, 0
    while r[24] != stop:
        s.waits, s.clock = 0, (r[25] + waited) % 69888      # not-address: T a frame of a 48K
        s.opcodes[s.memory[r[24]]]()
        waited += s.waits
    return waited


def play_dots(screen):
    """The window's dots of the screen bytes: 176 x 256"""
    np = _np()
    b = np.frombuffer(bytes(screen[:0x1800]), np.uint8)       # not-address: the bitmap's bytes
    y = np.arange(LINES)
    rows = (y >> 6) * 2048 + (y & 7) * 256 + (y >> 3 & 7) * 32          # not-address: how the screen's lines lie
    return np.unpackbits(b[rows[:, None] + np.arange(32)], axis=1).astype(bool)


def scenery(mem):
    """The cave's window as the game draws it from its map and two tile sets: 176 x 256"""
    np = _np()
    v = np.frombuffer(bytes(mem), np.uint8)
    word = lambda a: mem[a] | mem[a + 1] << 8
    at, lo, hi = word(V['map.at']), word(V['tiles.lo']), word(V['tiles.hi'])
    cells = v[(at + 96 * np.arange(ROWS)[:, None] + np.arange(32)) & 0xFFFF].astype(int)        # not-address: the map is 96 wide
    src = np.where(cells & 8, hi, lo) + ((cells & 0xF0) >> 1)
    b = v[(src[:, :, None] + np.arange(8)) & 0xFFFF]
    return np.unpackbits(b.transpose(0, 2, 1).reshape(LINES, 32), axis=1).astype(bool)


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1 and the sprites' palette."""

    def __init__(self, sim, patch, rom, **k):
        self.lib, self.rom = patch.pages, rom
        self.hook = bytearray(patch.pages[HOOK_PAGE])
        self.slots, self.colour, self.at, self.loads = {0: 0xFF, 1: 0xFF}, [0] * 256, 0, 0
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = bytes(mem[at:at + PAGE])
        if old == HOOK_PAGE:
            self.hook[:] = now
        elif now != (self.rom[at:at + PAGE] if old == 0xFF else self.lib[old]):
            self.c['a page of the pictures or the ROM was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.hook if v == HOOK_PAGE else self.lib[v]
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x50, 0x51):                 # not-address: slots 0 and 1
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number
        elif reg == 0x40:                       # not-address: NextReg number
            self.at = v
        elif reg == 0x41:                       # not-address: NextReg number
            if self.nr.get(0x43, 0) & 0x70 == 0x20:         # not-address: the sprites' first palette
                self.colour[self.at] = v
            self.at = self.at + 1 & 255

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                  # not-address: sprite patterns
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def sprites(self):
        """[(x, y, pattern place, first colour, number)] of those on show, later in front"""
        out = []
        for n, a in enumerate(self.attrs):
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBF != 0x80 or a[2] & 0x0E:
                    raise ValueError('a sprite of another kind: %s' % a)
                x = a[0] + 256 * (a[2] & 1)
                out.append(((x - 512 if x >= 384 else x) - 32, a[1] - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] & 0xF0, n))  # not-address: 9 bits
        return out

    def dots(self, place):
        np = _np()
        b = np.frombuffer(bytes(self.pattern[PAT * place:PAT * place + PAT]), np.uint8).reshape(16, 8)
        return np.stack((b >> 4, b & 15), 2).reshape(16, 16)


def lay(area, pic, x, y):
    """pic's dots that are not 0 into area (176 x 256) at x, y, cut at its edges"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(0, y), min(LINES, y + h), max(0, x), min(WIDE, x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0]


def signed(v):
    v &= 255
    return v - 256 if v >= 128 else v


class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, collect=0, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        rom = bytes(rom48())
        self.patch, self.rom, self.rom_p, self.speed = patch, rom, rom[:PAGE] + patch.page, speed
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom_p
        self.nx = Next(self.sim, patch, self.rom_p, speed=speed, fast=FAST)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.kept, self.collect, self.frame = [], collections.Counter(), collect, 0
        self.seen, self.own, self.last, self.last_seen = spritecheck.Passes(), lookcheck.Own(), None, None
        self.on = {}                    # kind -> [picture, column, row] as the original's screen holds it
        self.holes = None               # window dots where the flea's cells cut the dragon's (the flea inside the dragon's box)
        self.inject, self.hit, self.depth, self.pics = None, False, 0, {}
        self.after_down = None
        self.start()

    def start(self):
        """The loader stub's set-up, as the Next runs it"""
        p, m, r = self.patch, self.sim.memory, self.sim.registers
        at = p.syms['SETUP_ORG']
        m[at:at + len(p.stub_extra)] = p.stub_extra
        sp, back = hwaddr.PRINTER_BUFFER + 200, hwaddr.PRINTER_BUFFER       # not-address: a stack for the set-up
        m[sp:sp + 2] = back.to_bytes(2, 'little')
        r[12], r[24] = sp, at
        while r[24] != back:
            self.sim.opcodes[m[r[24]]]()
        self.nx.set_speed(self.speed)

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def var(self, k):
        y = self.patch.syms
        return (self.nx.hook if self.nx.slots[0] != HOOK_PAGE else self.sim.memory)[y[k]]

    def var16(self, k):
        y = self.patch.syms
        h = self.nx.hook if self.nx.slots[0] != HOOK_PAGE else self.sim.memory
        return h[y[k]] | h[y[k] + 1] << 8

    def patched(self, pc, R, mem, stop):
        """-> error or None; the machine is left as the patched code leaves it."""
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], low, n, self.hit = pc, R[12], 0, False
        while n < 3000000:                      # not-address: instruction budget
            p = r[24]
            if p == stop and (n or pc in CALLS):
                self.depth = R[12] - low
                return None
            if pc in (CLS_MENU, CLS_END) and nx.slots[0] == 0xFF and r[24] < RAM and p < self.patch.syms['ROM_ORG']:     # the ROM's own CLS
                m2, r2 = quick_run(m, r, p, stop)
                m[:], r[:] = m2, r2
                continue
            if n == self.inject:                # an interrupt inside the hook
                r[12] = r[12] - 2 & 0xFFFF      # not-address: 16 bits
                m[r[12]], m[r[12] + 1] = p & 255, p >> 8
                r[24], r[15] = ISR_AT, r[15] & 0x80 | r[15] + 1 & 0x7F
                self.hit, n = True, n + 1
                self.c['interrupts inside a hook'] += nx.slots[0] == HOOK_PAGE
                continue
            ops[m[p]]()
            n += 1
            if nx.slots[0] == 0xFF:
                low = min(low, r[12])
        return 'the patched code did not come back'

    def figure_dots(self, mem, kind, f):
        """The figure's dots on the window as the original's cell writer puts them: (area of looks, body mask)"""
        np = _np()
        n, col, row = f
        if (kind, n) not in self.pics:
            d = dots(mem.__getitem__, kind, n)
            self.pics[kind, n] = d, look(np.pad(d, 1))
        ink_dots, pic = self.pics[kind, n]
        area = np.zeros((LINES, WIDE), np.uint8)
        lay(area, pic, 8 * col - 1, 8 * row - 1)
        box = np.zeros((LINES, WIDE), np.uint8)
        lay(box, ink_dots.astype(np.uint8), 8 * col, 8 * row)
        return area, box.astype(bool)

    def track(self, pc, R, mem):
        """What the original has on its screen after this place"""
        hl = R[6] << 8 | R[7]
        if pc in (FLEA, DRAGON):
            kind = 'flea' if pc == FLEA else 'dragon'
            at, step, count = PICS[kind]
            if BLANK <= hl < BLANK + 256:           # not-address: the blank cells
                sp = R[12]
                if (mem[sp] | mem[sp + 1] << 8 == DRAGON_AFTER) if kind == 'dragon' else (mem[sp] | mem[sp + 1] << 8 != FLEA_CAUGHT):
                    return                      # the draw behind it comes at once
                self.on.pop(kind, None)
                return
            n = (hl - at) // step
            if not 0 <= n < count or (hl - at) % step:
                self.fail('a figure is drawn from another place', ('%04X' % hl,))
                return
            if kind == 'flea':
                self.on[kind] = [n, mem[V['flea.x']], mem[V['flea.y']]]
            else:
                col = signed(mem[V['dragon.x']] - mem[V['scroll.x']])
                row = signed(mem[V['dragon.y']] - mem[V['scroll.y']])
                if -5 <= col < 32 and -3 <= row < ROWS:     # not-address: some cell of it on the window
                    self.on[kind] = [n, col, row]
                else:
                    self.on.pop(kind, None)
        elif pc in SCROLL:
            dx, dy = SCROLL[pc]
            for f in self.on.values():
                f[1] += dx
                f[2] += dy
        else:
            self.on = {}

    def cells(self, kind):
        """The figure's cells on the window, a mask of dots"""
        np = _np()
        out = np.zeros((LINES, WIDE), np.uint8)
        if kind in self.on:
            _n, col, row = self.on[kind]
            wide, lines = SIZE[kind]
            lay(out, np.ones((lines, wide * 8), np.uint8), 8 * col, 8 * row)
        return out.astype(bool)

    def cut(self, pc, erase, was_dragon):
        """Where one figure's cells have been written into the other's since that one was drawn (one cell writer, the later on top): not
        compared. In the game the flea inside the dragon's box is caught at once; only a recording with the catch switched off stays there."""
        np = _np()
        if self.holes is None:
            self.holes = np.zeros((LINES, WIDE), bool)
        if pc in SCROLL:
            dx, dy = SCROLL[pc]
            self.holes = np.roll(self.holes, (8 * dy, 8 * dx), (0, 1))
        elif pc == DRAGON:
            if erase:
                self.holes |= self.cells('flea') & was_dragon
            else:                           # its cells written again; the flea's under them are the dragon's now
                self.holes &= ~self.cells('dragon')
                self.holes |= self.cells('flea') & self.cells('dragon')
        elif pc == FLEA:
            self.holes &= ~self.cells('flea')
            self.holes |= self.cells('flea') & self.cells('dragon')
        else:
            self.holes[:] = False

    def layer(self):
        """The sprite layer as (colour number with the colour, body mask of the flea's and of the dragon's sixteen)"""
        np, nx = _np(), self.nx
        have = np.zeros((LINES, WIDE), np.uint16)
        bodies = {0: np.zeros((LINES, WIDE), np.uint8), 16: np.zeros((LINES, WIDE), np.uint8)}
        lines = np.zeros(LINES + 64, np.int32)
        shown = nx.sprites()
        for x, y, place, first, _n in shown:
            d = nx.dots(place)
            table = np.array([0] + [256 * e + nx.colour[first + e] for e in range(1, 16)], np.uint16)
            lay(have, table[d], x, y)
            lay(bodies[first], (d == BODY).astype(np.uint8), x, y)
            lines[max(0, y):max(0, y + 16)] += 1
        self.c['most sprites'] = max(self.c['most sprites'], len(shown))
        self.c['most sprites on a line'] = max(self.c['most sprites on a line'], int(lines.max()))
        return have, {'flea': bodies[0].astype(bool), 'dragon': bodies[16].astype(bool)}

    def sprites_against(self, mem, where):
        """The sprite layer against what the original holds on its screen: every role, the flea in front"""
        np = _np()
        want = np.zeros((LINES, WIDE), np.uint16)
        areas = {}
        for kind in ('dragon', 'flea'):
            if kind in self.on:
                area, box = self.figure_dots(mem, kind, self.on[kind])
                areas[kind] = box
                cols = (YELLOW, 0, 0)
                for role in (BODY, INSIDE, OUTLINE):
                    want[area == role] = 256 * role + cols[role - 1]
        have, bodies = self.layer()
        if self.holes is not None and self.holes.any():
            self.c['looks with the flea inside the dragon\'s box (those cells not compared)'] += 1
            want[self.holes], have = 0, np.where(self.holes, 0, have)
        self.c['sprite dots compared'] += int((want != 0).sum())
        if (want != have).any():
            y, x = [int(v[0]) for v in np.nonzero(want != have)]
            self.fail('the figures are not the original\'s', (where, int((want != have).sum()), 'x %d y %d' % (x, y), int(want[y, x]), int(have[y, x]), dict(self.on)))
        return areas, bodies

    def loop(self, mem, check_screen=True):
        """A pass of the main loop: the original's screen is the bare cave with the sprites' body dots over it"""
        np = _np()
        self.c['passes compared'] += 1
        if not check_screen:
            return
        key = (bytes(mem[hwaddr.SCREEN:hwaddr.SCREEN + 0x1800]), repr(self.on), repr(self.nx.attrs),        # not-address: the bitmap
               mem[V['map.at']] | mem[V['map.at'] + 1] << 8, None if self.holes is None else self.holes.tobytes())
        if key == self.last:                # nothing has changed since the pass before: its result stands
            self.seen.add(self.frame, *self.last_seen)
            return
        areas, bodies = self.sprites_against(mem, 'pass')
        screen = play_dots(mem[hwaddr.SCREEN:hwaddr.SCREEN + 0x1800])      # not-address: the bitmap
        base = scenery(mem)
        both = base | bodies['flea'] | bodies['dragon']
        if self.holes is not None:
            both = np.where(self.holes, screen, both)
        if (screen != both).any():
            y, x = [int(v[0]) for v in np.nonzero(screen != both)]
            if os.environ.get('BUGA_DBG'):
                ys, xs = np.nonzero(screen != both)
                print('DBG', self.frame, self.on, 'x', xs.min(), xs.max(), 'y', ys.min(), ys.max(), 'orig', int(screen[screen != both].sum()))
            self.fail('the original shows other dots than the cave and the sprites', (int((screen != both).sum()), 'x %d y %d' % (x, y), dict(self.on)))
        cells = 0
        have_kinds = []
        for kind, box in areas.items():
            lit = screen & box
            if lit.any():
                have_kinds.append(kind) if (bodies[kind] & lit).sum() == lit.sum() else None
                n, col, row = self.on[kind]
                at = hwaddr.ATTR + 32 * min(max(row, 0), ROWS - 1) + min(max(col, 0), 31)
                if mem[at] & 0x47 != 6:             # not-address: ink 6, not bright
                    self.c['cells under a figure in another ink'] += 1
                cells += 1
                if not self.c['passes compared'] % 2:
                    self.own.add(self.frame, kind, zip(*(v.tolist() for v in np.nonzero(bodies[kind]))),
                                 zip(*(v.tolist() for v in np.nonzero(lit))),
                                 covered=() if self.holes is None else zip(*(v.tolist() for v in np.nonzero(self.holes))))
        for kind in areas:                  # the cells a figure covers: their colour is the cave's own empty cell's (ink 6)
            self.c['visible cells under a figure'] += len(set(zip(*(v.tolist() for v in np.nonzero(self.cells(kind)[::8, ::8])))))
        self.last, self.last_seen = key, ([k for k, box in areas.items() if (screen & box).any()], have_kinds)
        self.seen.add(self.frame, *self.last_seen)

    def step(self, pc, R, mem, speed=None, compare=True):
        nx, c = self.nx, self.c
        if pc == LOOP:
            if mem[V['in.play']] == 255:
                self.loop(mem)
            return
        c[NAMES[pc]] += 1
        if self.kept[pc] < self.collect:
            self.kept[pc] += 1
            self.states.append((pc, list(R), mem))
        if speed is not None:
            nx.set_speed(speed)
        was = nx.nr[7] & 3
        sp = R[12]
        stop = S('local.room.go') if pc == ROOM else pc + 3 if pc in CALLS else mem[sp] | mem[sp + 1] << 8
        nx.real = nx.now()
        nx.t_last = R[25]
        t0 = nx.real
        before = self.layer()[0] if pc in SCROLL else None
        err = self.patched(pc, R, mem, stop)
        name = NAMES[pc]
        if not self.hit:
            mo, ro = quick_run(mem, R, pc, stop)
        else:                                   # an interrupt came inside: the original takes the same interrupt at the site
            mi, ri = bytearray(mem), list(R)
            ri[12], ri[15] = ri[12] - 2, ri[15] & 0x80 | ri[15] + 1 & 0x7F
            mi[ri[12]:ri[12] + 2] = pc.to_bytes(2, 'little')
            mi, ri = quick_run(mi, ri, ISR_AT, pc)
            mo, ro = quick_run(mi, ri, pc, stop)
        if err:
            return self.fail(err, (name,))
        m, r = self.sim.memory, list(self.sim.registers)
        spent = nx.now() - t0
        t_orig = ro[25] - R[25] + (ula_waits(mem, R, pc, stop) if pc in SCROLL else 0)   # a shift writes the screen: a 48K makes it wait
        c['T original'] += t_orig
        c['T build'] += round(spent)
        c['T of ' + name] += round(spent)
        c['T orig of ' + name] += t_orig
        c['T most ' + name] = max(c['T most ' + name], round(spent))
        if pc in SCROLL:
            start, end = self.var16('v_from'), self.var16('v_end')
            c['scroll shifts'] += 1
            c['scroll: shift lines most'] = max(c['scroll: shift lines most'], (end - start) % FRAME_LINES)
            if start != LOW and not (LOW < start < LOW + 8):
                self.fail('the shift did not start below the cave', (name, start))
            if not LOW <= end < FRAME_LINES:
                self.fail('the shift runs into the picture', (name, start, end))
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('ROM not back', (name,))
        c['stack, most bytes'] = max(c['stack, most bytes'], self.depth)
        if self.depth > STACK_MAX:
            self.fail('too much stack', (name, self.depth))
        d = [(i, ro[i], r[i]) for i in CMP if ro[i] != r[i]]
        if ro[15] != r[15]:
            c['R of %s off by %d' % (name, (r[15] - ro[15]) & 127)] += 1
        if d:
            self.fail('registers differ', (name, d))
        for a, _old, new in self.patch.sites:           # the build's own bytes, the original's again
            m[a:a + len(new)] = mem[a:a + len(new)]
        a, b = bytearray(mo[RAM:]), bytearray(m[RAM:])
        if pc in (FLEA, DRAGON):                        # the original writes its cells to the screen; the build none
            at = hwaddr.SCREEN - RAM
            c['screen bytes the original wrote for figures'] += sum(x != y for x, y in zip(a[at:at + SCREEN_END], mem[hwaddr.SCREEN:hwaddr.SCREEN + SCREEN_END]))
            a[at:at + SCREEN_END] = mem[hwaddr.SCREEN:hwaddr.SCREEN + SCREEN_END]
        lo, hi = sp - STACK_MAX - RAM, sp - RAM
        a[lo:hi] = b[lo:hi]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % (i + RAM) for i in where[:6]]))
        was_on = {k: list(v) for k, v in self.on.items()}
        was_flea, was_dragon = self.cells('flea'), self.cells('dragon')
        erase = pc in (FLEA, DRAGON) and BLANK <= (R[6] << 8 | R[7]) < BLANK + 256           # not-address: the blank cells
        self.track(pc, R, mem)
        self.cut(pc, erase, was_dragon)
        if pc == FLEA:                      # where the flea was taken away inside the dragon's box
            self.holes |= was_flea & self.cells('dragon')
        for k, v in list(nx.c.items()):
            if v:
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0
        if pc in SCROLL:
            self.moved(pc, before, was_on)
        elif not compare:
            return
        if pc not in (FLEA, DRAGON) and pc not in SCROLL and nx.sprites():
            self.fail('sprites on show in a cleared screen', (name, len(nx.sprites())))
        if pc in (FLEA, DRAGON):
            self.sprites_against(mem, name)

    def moved(self, pc, before, was_on):
        """The sprites went as far as the screen's dots, in the same place of the code"""
        np = _np()
        after = self.layer()[0]
        dx, dy = SCROLL[pc]
        want = np.zeros_like(before)
        # only dots whose source was inside the window: what was cut off at its edge stays with the sprite
        src = before[max(0, -8 * dy):LINES - max(0, 8 * dy), max(0, -8 * dx):WIDE - max(0, 8 * dx)]
        want[max(0, 8 * dy):LINES - max(0, -8 * dy), max(0, 8 * dx):WIDE - max(0, -8 * dx)] = src
        inner = np.zeros(before.shape, bool)
        inner[max(0, 8 * dy):LINES - max(0, -8 * dy), max(0, 8 * dx):WIDE - max(0, -8 * dx)] = True
        self.c['sprite dots checked after a scroll'] += int((want != 0).sum())
        if ((want != after) & inner).any():
            self.fail('the sprites did not move with the cave', (NAMES[pc], int(((want != after) & inner).sum()), was_on))

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


PCS = tuple(a for a, _e, _n in HOOKS) + (LOOP,)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect)

    def frame_end(sim):
        chk.frame += 1
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)

    def on_pc(pc, sim):
        chk.step(pc, list(sim.registers), bytes(sim.memory[0:0x10000]))                       # not-address: 64K
    n, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)."""
    return checker.chk.c['T original'], checker.chk.c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

UNIT_EX = {}


def ground_state(patch, rom):
    """A made-up state of play: the game as it starts, in play, its window at the cave's first place"""
    ram = bytearray(patch.ram)
    ram[V['in.play'] - RAM] = 255
    for k in ('scroll.x', 'scroll.y'):
        ram[V[k] - RAM] = 8
    return bytearray(rom) + ram


def regs(hl=0, ret=0, f=0, mem=None):
    """Registers that would show a change, a stack in the printer buffer with ret on it"""
    sp = hwaddr.PRINTER_BUFFER + 240                    # not-address: a stack
    R = [0x55] * 13 + [0] + [0x55] * 12 + [1, 1, 0]
    R += [0] * (29 - len(R))
    R[0], R[1], R[2], R[3], R[4], R[5] = 0x5A, f, 0x11, 0x22, 0x33, 0x44
    R[6], R[7] = hl >> 8, hl & 255
    R[12], R[25], R[15], R[10], R[11] = sp, 0, 0x25, hwaddr.SYSVARS >> 8, 0x3A       # not-address: IY as the ROM's interrupt needs it
    if mem is not None:
        mem[sp:sp + 2] = ret.to_bytes(2, 'little')
    return R


class Scene:
    """Figures put where a case wants them by the game's own draws, then events; the screen is the original's"""

    def __init__(self, chk, ground, speed=0):
        self.chk, self.m, self.speed = chk, bytearray(ground), speed
        chk.on = {}
        for i in range(hwaddr.SCREEN, hwaddr.SCREEN + 0x1800):      # not-address: the bitmap
            self.m[i] = 0
        chk.holes = None
        self.call(ROOM)                 # the build's figures off, as the original's screen is

    def call(self, pc, hl=0, ret=0x7000, f=0, inject=None):          # not-address: a made-up return place
        chk = self.chk
        R = regs(hl, ret, f, self.m)
        chk.inject = inject
        chk.step(pc, R, bytes(self.m), self.speed)
        chk.inject = None
        stop = S('local.room.go') if pc == ROOM else pc + 3 if pc in CALLS else ret
        if pc not in CALLS:
            self.m = bytearray(quick_run(self.m, R, pc, stop)[0])

    def flea(self, n, col, row, **k):
        self.m[V['flea.x']], self.m[V['flea.y']] = col, row
        self.call(FLEA, PICS['flea'][0] + 32 * n, **k)

    def dragon(self, n, col, row, **k):
        self.m[V['dragon.x']] = self.m[V['scroll.x']] + col & 255
        self.m[V['dragon.y']] = self.m[V['scroll.y']] + row & 255
        self.call(DRAGON, PICS['dragon'][0] + 192 * n, **k)


FLEA_AT = ((0, 0), (30, 0), (0, 20), (30, 20), (15, 10))
DRAGON_AT = ((-5, 5), (-3, 0), (-1, 18), (0, -3), (5, -1), (10, 8), (26, 19), (29, 21), (31, -2), (-6, 5), (32, 3), (4, -4), (6, 22))


def unit_tests(patch, states=(), enough=None):
    """Every picture at the window's edges, every erase, the four scrolls with both figures, the clears, each at the four speeds and with an
    interrupt at many points inside. enough: stop at so many failures (a broken build)."""
    chk = Checker(patch)

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough
    ground = ground_state(patch, chk.rom)

    def check(s):
        chk.sprites_against(bytes(s.m), 'case')
    try:
        for n in range(FLEA_PICS):
            for i, (col, row) in enumerate(FLEA_AT):
                s = Scene(chk, ground, (n + i) % 4)
                s.flea(n, col, row)
                if i % 2:
                    s.call(FLEA, BLANK)                 # the erase before its move: the picture stays
                    check(s)
                s.call(FLEA, BLANK, ret=FLEA_CAUGHT)
                check(s)
            if full():
                break
        for n in range(DRAGON_PICS):
            for i, (col, row) in enumerate(DRAGON_AT):
                s = Scene(chk, ground, (n + i) % 4)
                s.dragon(n, col, row)
                s.flea(n, 12, 2)
                if i % 3 == 0:
                    s.call(DRAGON, BLANK)
                    check(s)
                if i % 3 == 1:
                    s.call(DRAGON, BLANK, ret=DRAGON_AFTER)     # the erase before its move: the picture stays
                    check(s)
                if full():
                    break
            if full():
                break
        for i, pc in enumerate((LEFT, RIGHT, UP, DOWN)):
            for k, (col, row) in enumerate(((10, 8), (0, 1), (26, 18), (-3, -1))):
                s = Scene(chk, ground, k)
                s.dragon((i + k) % DRAGON_PICS, col, row)
                s.flea((i + k) % FLEA_PICS, 12 + k, 9)
                for a in range(hwaddr.SCREEN, hwaddr.ATTR + 704):   # something to move
                    s.m[a] = s.m[a] ^ (a * 37 + (a >> 5)) & 255
                s.call(pc)
                if full():
                    break
            if full():
                break
        for pc in (ROOM, CLS_MENU, CLS_END):
            for k in range(4):
                s = Scene(chk, ground, k)
                s.flea(k, 3 + k, 4)
                s.dragon(k, 12, 10)
                s.call(pc)
        cave_to_the_end(chk, ground)
        for k in range(0, 260, 7):                      # an interrupt at the k-th instruction of every hook
            if full():
                break
            s = Scene(chk, ground, k % 4)
            s.flea(k % FLEA_PICS, 5, 5, inject=k)
            s.dragon(k % DRAGON_PICS, 10 - 12 * (k % 2), 5, inject=k)
            s.call((LEFT, RIGHT, UP, DOWN)[k % 4], inject=k * 11)
            s.call(ROOM, inject=k % 40)
        for pc, R, mem in list(states):
            if pc in CALLS:
                chk.step(pc, R, mem)
    except (IndexError, ValueError, KeyError) as e:
        chk.fail('the case could not run', (repr(e),))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    u = collections.Counter({k[:-1] + ' FAIL!': v for k, v in chk.c.items() if k.endswith('!')})
    u['unit cases'] = sum(chk.c[k] for k in set(NAMES.values()))
    u['interrupts inside a hook'] = chk.c['interrupts inside a hook']
    u['most sprites'] = chk.c['most sprites']
    return u


def cave_to_the_end(chk, ground):
    """The whole cave draw, from its CALL to its return, as the original's: the game's own loop jumps into its first instructions, which a hook
    of the routine alone would not show"""
    m = bytearray(ground)
    for a in range(hwaddr.SCREEN, hwaddr.SCREEN + 0x1800):      # not-address: the bitmap
        m[a] = 0
    R = regs(m[V['map.at']] | m[V['map.at'] + 1] << 8, 0x7000, 0, m)       # not-address: a made-up return place
    sp, stop = R[12], ROOM + 3
    want, rw = quick_run(m, R, ROOM, stop)
    err = chk.patched(ROOM, R, bytes(m), stop)
    have, rh = chk.sim.memory, chk.sim.registers
    skip = set(range(sp - 64, sp))                              # not-address: dead stack
    for a, _old, new in chk.patch.sites:
        skip.update(range(a, a + len(new)))
    bad = [a for a in range(RAM, 0x10000) if a not in skip and have[a] != want[a]]       # not-address: 64K
    regs_bad = [i for i in (*range(13), 15, 24) if rh[i] != rw[i]]
    chk.c['cave draws run to the end'] += 1
    if err or bad or regs_bad:
        chk.fail('the cave draw does not run as the original\'s', (err, ['%04X' % a for a in bad[:4]], regs_bad))


def _nops(n=3):
    return bytes(n)


NEGATIVES = (('the flea has no sprite', dict(poke={'neg_flea': _nops()})),
             ('the flea\'s erase leaves its sprite', dict(poke={'neg_foff': _nops()})),
             ('the dragon has no sprite', dict(poke={'neg_dragon': _nops()})),
             ('the dragon\'s erase leaves its sprites', dict(poke={'neg_doff': _nops()})),
             ('sprites stay on when the cave is drawn', dict(poke={'neg_room': _nops()})),
             ('sprites stay on on a cleared screen', dict(poke={'neg_cls': _nops()})),
             ('a picture\'s second row of sprites at the first', dict(poke={'neg_y': b'\0'})),
             ('the flea stays in a sideways scroll', dict(poke={'neg_fmove': _nops()})),
             ('the dragon stays in a sideways scroll', dict(poke={'neg_dmove': _nops()})),
             ('the cave\'s top row not moved left', dict(poke={'neg_left': b'\x0e\x01'})),
             ('the cave\'s top row not moved right', dict(poke={'neg_right': b'\x0e\x01'})),
             ('the cave\'s top row not moved up', dict(poke={'neg_up': b'\x0e\x01'})),
             ('the cave\'s bottom row not moved down', dict(poke={'neg_down': b'\x0e\x13'})),
             ('an interrupt in a hook loses its R', dict(poke={ISR_AT: 'isr'})),
             ('the cave draw\'s rows do not start at their first column', dict(row_start=True)))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    out = []
    for n, k in NEGATIVES:
        k = dict(k)
        row_start = k.pop('row_start', False)
        if k.get('poke', {}).get(ISR_AT) == 'isr':
            at = int(load_profile()['hooks']['syms']['isr'], 16)
            k['poke'] = {ISR_AT: b'\xc3' + at.to_bytes(2, 'little')}
        p = applied(Patch(**k), z80)
        if row_start:                           # the LD E,0 the row loop jumps to is gone, as under a JP at the routine's start
            p.sites.append((S('local.room.go') + 2, b'\x1e\x00', bytes(2)))
        out.append((n, p))
    return out


# ---- auto ------------------------------------------------------------------------------------------------------------------

VIS_METHOD = 'colour cells under the figures at every pass of the main loop: the build writes no attribute, the screen is the original\'s'
VIS_NONE = 'a figure stands only on empty cave cells whose own colour is already its yellow (ink 6, not bright): the original has no clash to remove'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (flea and dragon as ready-made sprites over the bare cave; the cave scrolls in one step)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(patch.art.at), len(patch.art.patterns)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['passes compared'] or not c['flea draws'] or not c['dragon draws'] or not c['scroll shifts']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, verify.last.seen, declared='')
        if verify.last.seen.without or not verify.last.seen.figures:
            fails['figures without a sprite'] = verify.last.seen.without
        looks = lookcheck.own(runchecks.RUN, verify.last.own)
        if verify.last.own.wrong or not verify.last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, every picture at the edges -> %s' % (u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d passes compared; %d sprite dots; most sprites %d, on a line %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in dict.fromkeys(NAMES.values())), c['passes compared'],
            c['sprite dots compared'], c['most sprites'], c['most sprites on a line'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            T of the places (build / original, 3.5 MHz, no contention): %s; shift at most %d raster lines from line %d; stack %d bytes' % (
            ', '.join('%s %d/%d' % (k, c['T of ' + k] // c[k], c['T orig of ' + k] // c[k]) for k in dict.fromkeys(NAMES.values()) if c[k]),
            c['scroll: shift lines most'], LOW, c['stack, most bytes']))
        say('            ' + looks)
        if c['cells under a figure in another ink']:
            say('            figure cells in another ink than yellow at %d passes' % c['cells under a figure in another ink'])
        for k, v in list(ex.items()) + (list(UNIT_EX.items()) if u else []):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible cells under a figure'], c['cells under a figure in another ink'], 0,
                                     original_zero_reason=VIS_NONE).get('status') != 'fail' and ok
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
