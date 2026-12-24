"""Samurai Warrior: The Battles of Usagi Yojimbo (Firebird, 1988, 48K) - engine 'samurai_warrior': the rabbit, his enemies and
everybody he meets as hardware sprites. Facts and design: games/samurai_warrior.md; hooks: asm/samurai_warrior_hooks.asm; the
game's places: docs/sites/samurai_warrior.json ("register": true; no game address stands in this module).

The game draws every picture anew in a back buffer: scenery, then the figures from up to four records (mask and ink), then it
copies the buffer to the screen. 24 changed bytes let the figure plotter write back what it read, in the same time. One hook in
place of the copy shows the scenery alone and the records' figures as sprites, both changed below the window; then it runs the
game's own plotter once more with its own bytes, so memory ends as the original leaves it.

A figure is made of up to four pictures of the game. The build makes the sprite patterns of every figure the game was seen to
draw (docs/profiles/samurai_warrior.json, `poses`: which bytes of a record they are, no picture); a figure that is not among them
is made by the hook itself, once, by the same rule.

verify() replays the recording on the original; at every picture it runs the original's code and the build's from the same
state: registers (R included), memory, time, beam; the build's picture (scenery and sprites) against the original's, pixel by
pixel; the same at every colour step of a new scene and wherever the sprites go off.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, tailplace, visiblecheck

ENGINE = 'samurai_warrior'
T = sitetable.load(ENGINE)
S = T.site
_HERE = os.path.dirname(os.path.abspath(__file__))
_PROF = os.path.join(_HERE, '..', 'docs', 'profiles')

ROM_ORG = 0x386E                # not-address: the 48K ROM's free bytes (asm ROM_ORG)
ROM_END = 0x3D00                # not-address: their end
ALT_PAGE, STATE, WORK, INDEX, LIB = 24, 25, 26, 27, 32       # not-address: 8K pages (asm STATE, WORKPG, IDXPG, LIBPG)
GAMEPG, ROMPG = 10, 0xFF        # not-address: slot 2's own page, the ROM's MMU value
PAGE = 0x2000                   # not-address: an 8K page
RAM = hwaddr.BANK_SIZE
NMAX, ENTRY, KEYLEN = 224, 2048, 22
# state page (asm)
CODE_END, PTAB, HAS, HI, NEXT, FIRST, KTAB = 0x0A00, 0x0A00, 0x0A79, 0x0ABD, 0x0ABE, 0x0ABF, 0x0AC0     # not-address
HASHT, VTAB = 0x0B00, 0x0D00    # not-address
TTAB = 0x1400                   # not-address: in the work page
VIEW = (56, 16, 247, 127)       # the window: columns 7-30, lines 16-127
LEFT, TOP, ROWS = 1, 16, 112    # screen column of the buffer's column 0, line of its line 0
OFF = 32                        # sprite x, y of the screen's corner
LINE, LINES = 224, 312          # not-address: T a line, lines a frame
RECSIZE, MAXFIG = 41, 4

SPECTRUM = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]   # colours 0-15
BODY, RING, BLACK, NOTHING = 1, 7, 8, 0         # pattern values: 1 is the kind's own colour, the others Spectrum colours
WHITE, YELLOW, CYAN, RED, MAGENTA, GREEN, BRIGHT = 7, 14, 13, 10, 3, 12, 15       # colours the original shows
PLAYER = 63                     # his place in the colour table
RABBIT = WHITE                  # the rabbit's body: change it here
# one fixed colour a kind (the record's byte +0x22): change them here. The icicle keeps the ceiling's: another colour would tell
# the player which one is going to fall
KINDS = {0: ('puff', BRIGHT), 1: ('icicle', WHITE), 3: ('mole', RED), 4: ('mole', RED), 5: ('mole', RED), 6: ('mole', RED),
         15: ('mole', RED), 7: ('coin', YELLOW),
         9: ('peasant', GREEN), 10: ('peasant', GREEN), 11: ('peasant', GREEN), 19: ('innkeeper', GREEN),
         12: ('rhino', MAGENTA), 13: ('rhino', MAGENTA), 14: ('rhino', MAGENTA), 22: ('rhino', MAGENTA),
         18: ('panda', CYAN), 20: ('spotted_fighter', CYAN), 21: ('other_rabbit', BRIGHT)}
COLOURS = os.path.join(_PROF, 'samurai_warrior_colours.json')           # a painting read back; none yet
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': 'docs/profiles/samurai_warrior_colours.json', 'clear': False,
            'note': 'Samurai Warrior colour map (docs/COLOURS.md): key = ink byte of a picture (hex address, check = its value), '
                    'bit = pixel; a painted pixel takes the Spectrum colour given (1-15) in every figure made of that picture, '
                    'the rest keep the kind\'s: rabbit, ' + ', '.join(sorted({n for n, _ in KINDS.values()}))}
scenery_map = scenerypaint.ula_map

DRAW, DONE, WAIT = S('local.figures.draw'), S('local.figures.done'), S('local.wait')
COPY, SHOWN = S('copier.entry'), S('local.copy.done')
STEP, STEP_REST, SKY, SKY_REST = S('local.step.colours'), S('local.step.rest'), S('local.sky.colours'), S('local.sky.rest')
WIPE, WIPE_REST, BLACKEN, BLACK_REST = S('local.wipe.entry'), S('local.wipe.rest'), S('local.black.colours'), S('local.black.rest')
PLOTS = tuple(S('local.plot.' + c) for c in 'abcdefghijkl')
RECS, COUNT, SHIFT0, LINES0 = S('local.records'), S('local.figures.count'), S('local.shift.pages'), S('local.lines')
BUFFER, BUFFER_END = S('local.buffer.start'), S('local.buffer.end')
SITES = {WAIT: 'e_wait', COPY: 'e_copy', STEP: 'e_step', SKY: 'e_sky', WIPE: 'e_wipe', BLACKEN: 'e_black'}
SILENT = b'\xA7\xB7'            # AND A / OR A
INTERIORS = tuple(a + k for a in SITES for k in (1, 2)) + tuple(a + 1 for a in PLOTS)
CMP = list(range(24)) + [26, 27]        # every register, R included; not T and MEMPTR


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_samurai_warrior(snap):
    return T.accepts(snap)


# ---------------------------------------------------------------------------------------------
# the figures: a record's bytes -> bit planes -> sprite patterns
# ---------------------------------------------------------------------------------------------

def signed(v):
    return v - 256 if v > 127 else v


def key_of(get, rec):
    """The 22 bytes of a record that say what its picture is made of; what lies after its last part is old: cleared."""
    k = bytearray(get(rec + 0x0C + i) for i in range(KEYLEN))
    for q in (4, 10, 16):
        if not k[q]:
            k[q:] = bytes(KEYLEN - q)
            break
    return bytes(k)


def hash_of(key):
    a = 0
    for b in key:
        a = ((a << 1 | a >> 7) & 255) ^ b
    return a


def parts_of(key):
    """[(line, column, lines, bytes a line, picture)]: the main part, then what is drawn over it."""
    out = [(0, 0, key[0], min(key[1], 5), key[2] | key[3] << 8)]
    for q in (4, 10, 16):
        if not key[q]:
            break
        out.append((signed(key[q]), signed(key[q + 1]), key[q + 2], min(key[q + 3], 5), key[q + 4] | key[q + 5] << 8))
    return [p for p in out if p[2]]


ALL = (1 << 64) - 1


class Figure:
    """A figure on its own canvas of 64 x 64 pixels, not shifted, not mirrored: rows of 64 bits, the left pixel on top.
    col, line: the canvas's corner from the record's place (columns, lines); planes: {pattern value: rows}."""

    def __init__(self, peek, key, cmap=None, outline=True):
        parts = parts_of(key)
        left = min([p[1] for p in parts], default=0)
        self.line = min([p[0] for p in parts], default=0) - bool(parts)
        cols = min(8, max([p[1] + p[3] for p in parts], default=left) - left)
        h = self.rows = min(64, max([p[0] + p[2] for p in parts]) - self.line - 1) + 1 if parts else 0
        wide = 8 * cols + 32                    # two empty bytes either side, an empty line on top
        ink, mask, paint = [0] * h, [(1 << wide) - 1] * h, {}
        for line, col, n, w, a in parts:
            for y in range(line - self.line, line - self.line + n):
                for x in range(col - left, col - left + w):
                    if y < h and x < 8:
                        s = wide - 24 - 8 * x
                        m, i = peek(a), peek(a + 1)
                        ink[y] = ink[y] & ~((255 ^ m) << s) | i << s
                        mask[y] &= ~((255 ^ m) << s)
                        if cmap:
                            e = cmap.get('%04X' % (a + 1))
                            for b in range(8):
                                if i >> (7 - b) & 1 or not m >> (7 - b) & 1:
                                    paint[y, s + 7 - b] = e[2][b] if e and e[0] == i else 0
                    a += 2
        full = (1 << wide) - 1
        own = [i | m ^ full for i, m in zip(ink, mask)]
        # the pictures' ring is closed where their black reaches the edge; not below the last line, where the ground cuts the legs
        solid = [s | i << 1 | i >> 1 | (ink[y - 1] if y else 0) | (ink[y + 1] if y + 1 < h else 0)
                 for y, (s, i) in enumerate(zip(own, ink))] if cols > 1 else own
        near = [0] + solid + [0]
        ring = [s & ~(near[y] & near[y + 2] & s << 1 & s >> 1) & ~ink[y] for y, s in enumerate(solid)]
        if cols == 1:
            ring = [0] * h              # a picture one byte wide (the coin) is all its own colour
        side = lambda k: any(s >> wide - 8 - 8 * k & 255 for s in solid)       # noqa: E731
        lead = side(1) if parts else 0
        self.cols = min(8, cols + lead + (side(cols + 2) if parts else 0))
        self.col = left - lead
        at = 8 * (2 - lead)                     # the canvas's left edge
        cut = lambda rows: [((v << 64) >> (wide - at)) & ALL for v in rows]       # noqa: E731
        planes = {BODY: [s & ~i & ~r for s, i, r in zip(solid, ink, ring)], BLACK: ink}
        if outline:
            planes[RING] = ring
        for (y, b), c in paint.items():
            bit = 1 << b
            if c and solid[y] & bit and not ring[y] & bit:
                for q in planes.values():
                    q[y] &= ~bit
                planes.setdefault(9 if c == BODY else c, [0] * h)[y] |= bit         # value 1 is the kind's own colour
        self.planes = {v: cut(rows) for v, rows in planes.items()}
        # where the original shows something else: the ring that was not in the picture, and all of it in the build without outlines
        self.free = cut([s & ~o | (0 if outline else r) for s, o, r in zip(solid, own, ring)])
        self.rest = cut([o & ~(0 if outline else r) for o, r in zip(own, ring)])

    def entry(self):
        """The library entry: 4 x 4 patterns of 16 x 16 pixels, 4 bits a pixel."""
        out = bytearray(ENTRY)
        for v, rows in self.planes.items():
            for y, r in enumerate(rows):
                base = (y >> 4) * 512 + (y & 15) * 8
                for x in range(64) if r else ():
                    if r >> 63 - x & 1:
                        out[base + (x >> 4) * 128 + (x >> 1 & 7)] |= v << (0 if x & 1 else 4)
        return bytes(out)

    def meta(self):
        return bytes([self.col & 255, self.line & 255, self.cols + 1 >> 1, self.rows + 15 >> 4])


def load_poses():
    return [bytes.fromhex(k) for k in load_profile()['poses']]


def load_colours(path=None):
    """The colour map a build loads ($NEXCLASH_COLOURS, else COLOURS); {} when there is none."""
    from .recolour import build_colours_path
    p = path or build_colours_path(COLOURS)
    if not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return d.get('map', d) if isinstance(d, dict) else {}


def expand(outline=True):
    """The hook's table: eight pixels -> the four pattern bytes, for the light part, the ring and the ink."""
    t = bytearray(12 * 256)
    for k in range(4):
        for j, v in enumerate((BODY, RING if outline else NOTHING, BLACK)):
            for b in range(256):
                two = b >> (6 - 2 * k) & 3
                t[(3 * k + j) * 256 + b] = (two >> 1) * v << 4 | (two & 1) * v
    return bytes(t)


def scr(x, y):
    return hwaddr.SCREEN + ((y & 7) << 8 | (y & 0x38) << 2 | (y & 0xC0) << 5) + (x >> 3)


def colour_table(rabbit):
    t = bytearray([BRIGHT]) * 64
    for k, (_, c) in KINDS.items():
        t[k] = c
    t[PLAYER] = rabbit
    return bytes(t)


def colour_identity(peek):
    h = hashlib.md5()
    for k in load_poses():
        for _, _, n, w, a in parts_of(k):
            h.update(bytes(peek(a + i) for i in range(2 * n * w)))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'samurai-warrior-ink-1: %04X ink byte, bit = pixel',
            'inputs': h.hexdigest(), 'geometry': None}


# ---------------------------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------------------------

class _View:
    """What the sites table reads: a flat 64K memory."""
    machine = '48K'

    def __init__(self, ram):
        self.memory = bytes(RAM) + bytes(ram)


def flat_of(snap):
    return snap.banks[5] + snap.banks[2] + snap.banks[0]


class Patch:
    name = 'Samurai Warrior figures -> hardware sprites (24 bytes silence the plotter; one hook at the copy, two at the colours)'
    hook_page_data = b''
    uses_printer_buffer = keep_printer_buffer = True        # the game's stack lies there

    def __init__(self, prof=None, outline=True, rabbit=RABBIT, cmap=None, poses=None, silent=True):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.outline, self.rabbit, self.silent = outline, rabbit, silent
        self.cmap = load_colours() if cmap is None else cmap
        self.poses = load_poses() if poses is None else poses
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.page_code = bytes.fromhex(h['rom']), bytes.fromhex(h['page'])
        self.stub_extra, self.setup_call = bytes.fromhex(h['setup']), self.syms['setup']
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 + 100 > ROM_END or len(self.page_code) > CODE_END:
            raise ValueError('hooks too long')
        self.slot1, self.altrom = (ALT_PAGE, self.regblock), (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 120]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[ROM_ORG - PAGE:ROM_ORG - PAGE + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, None, b'\xC3' + self.syms[e].to_bytes(2, 'little')) for a, e in SITES.items()]
        if silent:
            self.sites += [(a, None, SILENT) for a in PLOTS]
        self.pages, self.extra_banks = {}, {}

    def prepare(self, peek):
        """The build's own pages from the unpatched game's memory: {8K page: bytes}."""
        state, work, index = bytearray(PAGE), bytearray(PAGE), bytearray(PAGE)
        state[:len(self.page_code)] = self.page_code
        for i, a in enumerate(PLOTS):
            state[PTAB + 4 * i:PTAB + 4 * i + 4] = a.to_bytes(2, 'little') + bytes((peek(a), peek(a + 1)))
        for y in range(ROWS):
            a = (peek(LINES0 + 2 * y) | peek(LINES0 + 2 * y + 1) << 8) + (VIEW[0] >> 3) - LEFT
            state[VTAB + 4 * y:VTAB + 4 * y + 4] = a.to_bytes(2, 'little') + scr(VIEW[0], TOP + y).to_bytes(2, 'little')
        state[KTAB:KTAB + 64] = colour_table(self.rabbit)
        state[HAS:HAS + 8] = b'\xFF' * 8
        work[TTAB:TTAB + 12 * 256] = expand(self.outline)
        lib = bytearray()
        for i, k in enumerate(self.poses):
            f = Figure(peek, k, self.cmap, self.outline)
            state[HASHT + i] = hash_of(k)
            index[32 * i:32 * i + KEYLEN + 4] = k + f.meta()
            lib += f.entry()
        n = len(self.poses)
        if n > NMAX - 16:
            raise ValueError('too many figures: %d' % n)
        state[HI] = state[NEXT] = state[FIRST] = n
        self.pages = {STATE: bytes(state), WORK: bytes(work), INDEX: bytes(index)}
        for i in range(0, len(lib), PAGE):
            self.pages[LIB + i // PAGE] = bytes(lib[i:i + PAGE]).ljust(PAGE, b'\0')
        return self

    def banks(self):
        have = dict(self.pages)
        have[ALT_PAGE] = self.page
        return {b: have.get(2 * b, bytes(PAGE)) + have.get(2 * b + 1, bytes(PAGE)) for b in sorted({p >> 1 for p in have})}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Samurai Warrior: a 48K state is expected')
        ram = bytearray(flat_of(snap))
        view = _View(ram)
        bad = T.check(view)
        if bad:
            raise ValueError('not the Samurai Warrior dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.prepare(view.memory.__getitem__)
        self.sites = [(a, bytes(ram[a - RAM:a - RAM + len(new)]), new) for a, _, new in self.sites]
        for a, _, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[i * RAM:(i + 1) * RAM]) for i in range(3))
        self.tail_place = None
        _restore_tail(self, snap)               # before the banks: it puts the tail's own bytes into self.page
        self.extra_banks = self.banks()


def _restore_tail(p, snap):
    """The start-up tail at 0x5B00 with the game's bytes put back before its first instruction (card patch.tail-restore): the
    converter's own place lies in data the game reads."""
    p.tail_addr = tailplace.FALLBACK
    enginekit.restore_tail(p, snap)
    p.tail_place = {'mode': 'restore', 'tail': p.tail_addr, 'length': p.tail_restore_bytes,
                    'restore': (p.slot1[1] + 20, p.altrom[1]), 'why': 'no byte of the game is dead: the tail\'s place is put back'}


class PlainPatch(tailplace.PlainAltrom):
    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)

    def apply(self, snap):
        _restore_tail(self, snap)
        self.extra_banks = {self.PAGE // 2: self.page + bytes(PAGE)}


def _nex_peek(nex):
    """The 64K view of a build's game, its patched places as in the original."""
    from .recolour import banks
    have = banks(nex)
    mem = bytearray(bytes(RAM) + have[5] + have[2] + have[0])
    for a, c in zip(PLOTS, 'abcdefghijkl'):
        mem[a:a + 2] = T.expected('local.plot.' + c)[:2]
    return mem.__getitem__


nex_peek = _nex_peek


def recolour(nex, cmap):
    """A build's bytes with another colour map: the library alone changes. -> (nex, info)."""
    from .recolour import banks, splice
    have = banks(nex)
    state = have[STATE >> 1][(STATE & 1) * PAGE:][:PAGE]
    p = Patch(cmap=cmap, rabbit=state[KTAB + PLAYER], outline=bool(have[WORK >> 1][(WORK & 1) * PAGE + TTAB + 256 + 255]))
    p.prepare(_nex_peek(nex))
    if p.pages[STATE] != state:
        raise ValueError('hook code or tables differ from this version\'s')
    out, changed = splice(nex, {b: v for b, v in p.banks().items() if b >= LIB >> 1})
    return out, {'banks changed': changed}


OPTIONS = (('Sprites', '_sprites.nex', {}, None, ''),
           ('No outline', '_nooutline.nex', {'outline': False}, figoutline.MENU, ''),
           ('Yellow', '_yellow.nex', {'rabbit': YELLOW}, 'Rabbit bright yellow', 'the rabbit bright yellow; the default build has him dark white'),
           ('Cyan', '_cyan.nex', {'rabbit': CYAN}, 'Rabbit bright cyan', 'the rabbit bright cyan; the default build has him dark white'))


def build(z80, out, name, say=print):
    """The plain build, the sprite build and one build an option, each booted. -> (ok, [(label, menu line, patch)])."""
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    path = lambda end: os.path.join(str(out), name + end)
    plain = path('.nex')
    pp = PlainPatch()
    zt.convert(str(z80), plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    bad = tailplace.boot_check(plain, str(z80), pp) + tailplace.boot_check(plain, str(z80), pp, nexload=True)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    ok, patches, toggles = not bad, [], {}
    for label, end, kw, menu, what in OPTIONS:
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
        elif menu:
            toggles[menu] = {'logic': False, 'what': what, 'default': os.path.basename(f), 'loading': None, 'colours': {}}
        else:
            say(tailplace.line(p.tail_place))
    with open(path('_outputs.json'), 'w') as f:
        json.dump({'default': os.path.basename(path('_sprites.nex')), 'plain': os.path.basename(plain), 'toggles': toggles}, f, indent=1)
    return ok, patches


# ---------------------------------------------------------------------------------------------
# machines: the original and the patched game (alt ROM; the build's pages at slots 0, 1 and 2 inside the hooks)
# ---------------------------------------------------------------------------------------------

class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _run(sim, stop, limit=3000000):
    """To one of the addresses `stop`; no interrupt runs here. -> the address, or None."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] not in stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return None
    return R[24]


STUB_SP = 0xFFF0                # not-address: the stack of the verifier's own machine for the setup run
BASE = 640                      # a picture line as a number: bit BASE - x is pixel x
WINDOW = sum(1 << BASE - x for x in range(VIEW[0], VIEW[2] + 1))


class Machine(hooklib.NextModel):
    """The patched Next beside the original: sprites, clip window, colours, the build's pages, alt ROM."""

    def __init__(self, patch):
        from skoolkit.simulator import Simulator
        self.patch, self.halves, self.free = patch, None, {}
        self.clip, self.clip_i = [0, 255, 0, 191], 0
        self.pal, self.pal_i = {}, 0
        self.pages = {k: bytearray(v) for k, v in patch.pages.items()}
        self.alt = bytearray(_rom_low() + patch.page)
        self.mapped = {hwaddr.NR_MMU0: ROMPG, hwaddr.NR_MMU0 + 1: ROMPG, hwaddr.NR_MMU0 + 2: GAMEPG}
        self.psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
        self.touched = []               # beam lines at which a sprite, a colour or the clip window changed on show
        self.tiles = {}
        mem = bytearray(65536)
        mem[:RAM] = self.alt
        mem[0xD000:0xD000 + len(patch.stub_extra)] = patch.stub_extra          # not-address: the setup origin
        mem[STUB_SP], mem[STUB_SP + 1] = 0xFE, 0xFF
        sim = Simulator(mem, {'SP': STUB_SP, 'PC': 0xD000})                    # not-address: the setup origin
        hooklib.NextModel.__init__(self, sim, speed=0, t_line=LINE, lines=LINES)
        self.mem = mem
        self.nr[0x15] = 1               # the setup itself must turn the sprites off
        if not _run(sim, (0xFFFE,), 200000):        # not-address: the return word above
            raise ValueError('setup does not return')
        self.set_speed(0)
        self.touched = []

    def nextreg(self, reg, val, *x):
        if reg in self.mapped:
            at = (reg - hwaddr.NR_MMU0) * PAGE
            now, img = self.mapped[reg], self.mem[at:at + PAGE]
            if now == ROMPG:
                self.rom_written = getattr(self, 'rom_written', False) or img != self.alt[at:at + PAGE]
            else:
                self.pages[now] = img
            if val != ROMPG and val not in self.pages:
                self.pages[val] = bytearray(PAGE)
            self.mem[at:at + PAGE] = self.alt[at:at + PAGE] if val == ROMPG else self.pages[val]
            self.mapped[reg] = val
        elif reg == 0x1C and val & 2:
            self.clip_i = 0
        elif reg == 0x19:
            self.clip[self.clip_i] = val
            self.clip_i = self.clip_i + 1 & 3
        elif reg == 0x40:
            self.pal_i = val
        elif reg == 0x41 and self.nr.get(0x43, 0) & 0xF0 == 0x20:       # the first sprite palette, counting up
            if self.pal.get(self.pal_i) != val and self.on():
                self.touched.append(('colour', self.line()))
            self.pal[self.pal_i] = val
            self.pal_i = self.pal_i + 1 & 255
        elif 0x35 <= reg <= 0x39:
            if self.attrs[self.aidx][reg - 0x35] != val and self.on():
                self.touched.append(('sprite', self.line()))
        elif reg == 0x15 and self.nr.get(0x15, 0) ^ val & 1:
            self.touched.append(('on' if val & 1 else 'off', self.line()))
        return hooklib.NextModel.nextreg(self, reg, val, *x)

    def on(self):
        return self.nr.get(0x15, 0) & 0x41 == 1

    def write_port(self, regs, port, value, *x):
        if port & 255 != 0x5B:
            return hooklib.NextModel.write_port(self, regs, port, value, *x)
        at = self.pidx
        if not at & 127 or self.halves is None:
            self.halves = self.shown_halves() if self.on() else set()
        if at >> 7 in self.halves:
            self.c['upload into a shown pattern!'] += 1
        self.pattern[at] = value
        self.pidx = at + 1 & 0x3FFF

    def bind(self, sim, mem):
        from .z80n import install
        from skoolkit.simutils import T as TREG
        self.mem = mem
        self.real = self.now()
        self.sim, self.R = sim, sim.registers
        self.t_last = sim.registers[TREG]
        self.rom_written = False
        install(sim, self.nextreg)
        sim.set_tracer(self)

    def at_line(self, line):
        """The real time moved on to this beam line (of a next frame)."""
        self.real, self.t_last = float((self.now() // (LINES * LINE) + 2) * LINES * LINE + line * LINE), self.R[25]

    def tile(self, half):
        """16 rows of {pattern value: 16-bit row} of a pattern."""
        b = bytes(self.pattern[half * 128:half * 128 + 128])
        if b not in self.tiles:
            rows = []
            for y in range(16):
                row = {}
                for x in range(16) if any(b[y * 8:y * 8 + 8]) else ():
                    v = b[y * 8 + x // 2] >> (0 if x & 1 else 4) & 15
                    if v:
                        row[v] = row.get(v, 0) | 1 << 15 - x
                rows.append(row)
            self.tiles[b] = rows
        return self.tiles[b]

    def layer(self):
        """{line: {palette index: pixels}} the sprites show inside the clip window; a higher number in front."""
        out = {}
        x1, x2, y1, y2 = self.clip
        win = sum(1 << BASE - x for x in range(x1, x2 + 1))
        for a in self.attrs if self.on() else ():
            if a[3] & 0x80:
                x, y = (a[0] + (a[2] & 1) * 256 + 64) % 512 - 64 - OFF, a[1] + (a[4] & 1) * 256 - OFF
                for j, row in enumerate(self.tile((a[3] & 63) * 2 + (a[4] >> 6 & 1))):
                    if row and y1 <= y + j <= y2:
                        lay(out.setdefault(y + j, {}), {(a[2] & 0xF0) + v: (rev(r, 16) if a[2] & 8 else r) << BASE - x - 15 & win
                                                       for v, r in row.items()})
        return {y: r for y, r in out.items() if any(r.values())}

    def shown(self):
        return sum(1 for a in self.attrs if a[3] & 0x80) if self.on() else 0


def _rom_low():
    from .build import rom48
    return rom48()[:PAGE]


def rev(v, n):
    return int(bin(v | 1 << n)[:2:-1], 2)


def lay(row, new):
    """Pixels over a line: {colour: pixels}."""
    over = 0
    for p in new.values():
        over |= p
    for c in row:
        row[c] &= ~over
    for c, p in new.items():
        if p:
            row[c] = row.get(c, 0) | p


# ---------------------------------------------------------------------------------------------
# the model: what the records ask for; and the comparisons
# ---------------------------------------------------------------------------------------------

class Model:
    """The pictures of the game's records, drawn by the engine (cached)."""

    def __init__(self, patch, peek):
        self.patch, self.peek, self.have, self.colours = patch, peek, {}, colour_table(patch.rabbit)
        self.rows = [peek(LINES0 + 2 * y) | peek(LINES0 + 2 * y + 1) << 8 for y in range(ROWS)]        # the buffer's lines

    def fig(self, key):
        if key not in self.have:
            self.have[key] = Figure(self.peek, key, self.patch.cmap if key in self.patch.poses else None, self.patch.outline)
        return self.have[key]

    def layer(self, get):
        """-> ({line: {palette index: pixels}}, [kind of each figure])"""
        out, kinds, loose = {}, [], {}
        n = get(COUNT)
        for i in range(n):
            r = RECS + RECSIZE * i
            k = PLAYER if i == n - 1 else get(r + 0x22)
            f = self.fig(key_of(get, r))
            kinds.append(k)
            shift = get(r + 5) - SHIFT0
            x = (signed(get(r)) + LEFT) * 8
            x = x + 31 - shift - f.col * 8 - 63 if get(r + 2) else x + shift + f.col * 8
            off = self.colours[k & 31 if k != PLAYER else k] << 4
            for v, rows in list(f.planes.items()) + [('free', f.free), ('rest', f.rest)]:
                for j, p in enumerate(rows):
                    y = TOP + get(r + 1) + f.line + j
                    if p and VIEW[1] <= y <= VIEW[3]:
                        q = (rev(p, 64) if get(r + 2) else p) << BASE - x - 63 & WINDOW
                        if v in ('free', 'rest'):
                            loose.setdefault((i, y), {})[v] = q
                        else:
                            out.setdefault((i, y), {})[off + v] = q
        lines = {}
        for (i, y), row in sorted(out.items()):
            lay(lines.setdefault(y, {}), row)
        own = {}
        for (i, y), row in sorted(loose.items()):
            lay(own.setdefault(y, {}), row)
        self.free = {y: row.get('free', 0) for y, row in own.items()}
        return {y: r for y, r in lines.items() if any(r.values())}, kinds


def bits(mem, y):
    """The window's line y on the screen: pixels set."""
    a = scr(VIEW[0], y)
    return int.from_bytes(mem[a:a + 24], 'big') << BASE - VIEW[2]


def colour(index, step=None):
    """The colour byte a palette index must have: index 16c + i; step: the colour number of a scene's step."""
    c, i = index >> 4, index & 15
    if i in (0, BLACK):
        return 0
    return SPECTRUM[step if step is not None else c if i == BODY else i]


def picture(m, o, p, want, c, step=None):
    """The build's picture against the original's: every pixel and every colour cell of the window."""
    fl, got = [], m.layer()
    clean = lambda rows: {y: {k: v for k, v in r.items() if v} for y, r in rows.items()}
    if clean(got) != clean(want):
        a, b = clean(got), clean(want)
        y = min(y for y in set(a) | set(b) if a.get(y) != b.get(y))
        fl.append('sprites: line %d shows %s, expected %s' % (y, {k: hex(v) for k, v in a.get(y, {}).items()}, {k: hex(v) for k, v in b.get(y, {}).items()}))
    used = {k for r in got.values() for k in r}
    wrong = sorted(k for k in used if m.pal.get(k) != colour(k, step))
    if wrong:
        fl.append('sprite colours: %s differ' % wrong[:6])
    if m.clip != [VIEW[0], VIEW[2], VIEW[1], VIEW[3]]:
        fl.append('clip window differs')
    for y in range(VIEW[1], VIEW[3] + 1):
        r = got.get(y, {})
        over = black = 0
        for k, v in r.items():
            over |= v
            black |= v if k & 15 == BLACK else 0
        free = m.free.get(y, 0)         # the ring closed where the picture has none, or left out: not the original's pixel
        if (bits(p, y) & ~over | black) & ~free != bits(o, y) & ~free:
            fl.append('picture: line %d differs from the original' % y)
            break
        c['sprite pixels compared'] += bin(over & ~free).count('1')
        c['ring pixels the picture does not have'] += bin(over & free).count('1')
    a = hwaddr.ATTR
    if o[a:a + hwaddr.ATTR_SIZE] != p[a:a + hwaddr.ATTR_SIZE]:
        fl.append('colour cells differ')
    c['most sprites shown'] = max(c['most sprites shown'], m.shown())
    return fl


def compare(so, sp_, o, p, m, regs=CMP):
    """Registers, all memory but the window's pixels, pages and speed after an event."""
    fl = ['register %d: original %02X, patched %02X' % (i, so.registers[i], sp_.registers[i])
          for i in regs if so.registers[i] != sp_.registers[i]]
    if m.rom_written or p[:RAM] != m.alt or any(v != (GAMEPG if k == hwaddr.NR_MMU0 + 2 else ROMPG) for k, v in m.mapped.items()):
        fl.append('ROM written, or a page not given back')
    q = bytearray(p)
    for a in m.psite:
        q[a] = o[a]
        if p[a] != m.psite[a]:
            fl.append('memory: the build\'s own byte at %04X not put back' % a)
            break
    if o[hwaddr.ATTR:] != q[hwaddr.ATTR:]:
        top = so.registers[12]          # bytes under the stack are dead
        ad = next((a for a in range(hwaddr.ATTR, 65536) if o[a] != q[a] and not 0 < top - a <= 16), None)
        if ad is not None:
            fl.append('memory: %04X original %02X, patched %02X' % (ad, o[ad], q[ad]))
    if o[hwaddr.SCREEN:hwaddr.ATTR] != p[hwaddr.SCREEN:hwaddr.ATTR]:
        for y in range(192):
            a = scr(0, y)
            if o[a:a + 7] != p[a:a + 7] or o[a + 31] != p[a + 31] or not VIEW[1] <= y <= VIEW[3] and o[a:a + 32] != p[a:a + 32]:
                fl.append('screen outside the window at line %d' % y)
                break
    if m.c['upload into a shown pattern!']:
        fl.append('beam: a pattern on show was written')
        m.c['upload into a shown pattern!'] = 0
    return fl


# T the original takes, in lines, with its memory waits (SkoolKit's CMIOSimulator), by the beam line of the entry
# (252: the 180 lines waited before the copy at line 120 and the copy; 73 and 159: the copy after a sword's click)
COPY_LINES = {73: 219.3, 252: 395.4, 159: 215.3}
ENTRIES = (252, 252, 252, 73, 252, 252, 159)
STEP_LINES = {27: 13.09}


def _pair(m, mem, R, pc):
    """(original's simulator and memory, the build's) from one state at pc; the build's screen window is its own."""
    from .simpool import machine
    R = list(R)
    R[24] = pc
    o, p = bytearray(mem), bytearray(mem)
    so = machine(_rw(), o, list(R), 'o')
    so.set_tracer(_NoPorts())
    p[:RAM] = m.alt
    for a, v in m.psite.items():
        p[a] = v
    if getattr(m, 'window', None):
        for y, b in m.window:
            p[scr(VIEW[0], y):scr(VIEW[0], y) + 24] = b
    sp_ = machine(_rw(), p, list(R), 'p')
    m.bind(sp_, p)
    return so, o, sp_, p


def _keep(m, p):
    m.window = [(y, bytes(p[scr(VIEW[0], y):scr(VIEW[0], y) + 24])) for y in range(VIEW[1], VIEW[3] + 1)]


def picture_event(m, model, mem, R, c, line=None):
    """One picture, original and build, from the first figure into the buffer to the end of the copy."""
    fl, mem = [], bytes(mem)
    m.n = getattr(m, 'n', -1) + 1
    line = ENTRIES[m.n % len(ENTRIES)] if line is None else line
    so, o, sp_, p = _pair(m, mem, R, DRAW)
    want, kinds = model.layer(mem.__getitem__)
    m.free = model.free
    speed = m.nr.get(7, 0) & 3
    if not _run(so, (DONE,)) or not _run(sp_, (DONE,)):
        return ['the figures were not drawn']
    if so.registers[25] != sp_.registers[25]:
        fl.append('time: the silent plotter takes %d T, the original %d' % (sp_.registers[25], so.registers[25]))
    if m.patch.silent and p[BUFFER:BUFFER_END] != mem[BUFFER:BUFFER_END]:
        fl.append('buffer: the silent plotter changed the scenery')
    clean = bytes(mem)
    so.registers[24] = sp_.registers[24] = WAIT if line == 252 else COPY
    m.at_line(line)
    t0, before = m.now(), m.shown()
    m.touched = []
    try:
        lines = {}
        if line == 252:
            if not _run(so, (COPY,)) or not _run(sp_, (COPY,)):
                return ['the wait before the copy did not end']
            fl += ['register %d at the copy: original %02X, patched %02X' % (i, so.registers[i], sp_.registers[i])
                   for i in CMP if so.registers[i] != sp_.registers[i] and i not in (16, 17)]      # AF' holds a buffer byte: the scenery's here
        view, back = m.patch.syms['h_view'], m.patch.syms['h_copy.negs']
        for name, stop in (('view', view), ('shown', back), ('end', SHOWN)):
            if not _run(sp_, (stop,)):
                return ['hook did not reach %s' % name]
            lines[name] = m.line()
        if not _run(so, (SHOWN,)):
            return ['original did not copy']
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return fl + ['hook crashed: %s' % str(x)[:80]]
    fl += compare(so, sp_, o, p, m)
    if all(mem[RECS + RECSIZE * i + 5] - SHIFT0 in (1, 3, 5, 7) for i in range(mem[COUNT])):
        fl += picture(m, o, p, want, c, getattr(m, 'step', None))
    else:                               # never in the recording; seen once in forced play (games/samurai_warrior.md)
        c['pictures with a figure the original draws as rubbish for want of a shift table'] += 1
    c['pictures'] += 1
    c['figures shown'] += len(kinds)
    for k in kinds:
        c['shown: ' + ('rabbit' if k == PLAYER else KINDS.get(k, ('kind %d' % k,))[0])] += 1
    if before and (lines['view'] <= VIEW[3] or lines['shown'] <= VIEW[3] and lines['shown'] >= VIEW[1]):
        fl.append('beam: the window changed from line %d to %d' % (lines['view'], lines['shown']))
    late = [n for w, n in m.touched if VIEW[1] <= n <= VIEW[3]]
    if late:
        fl.append('beam: %d sprite changes on the window, first at line %d' % (len(late), late[0]))
    took, want_t = (m.now() - t0) / LINE, COPY_LINES[line]
    c['copies timed'] += 1
    c['copy: lines ahead of the original at most'] = max(c['copy: lines ahead of the original at most'], int(want_t - took + .999))
    over = took - want_t
    if over > 0:
        made = line != 252 and m.pages[STATE][NEXT] != m.__dict__.get('made', m.patch.pages[STATE][NEXT])
        c['copies later than the original'] += 1
        if not made:
            fl.append('time: the copy ends %.1f lines after the original\'s (entered at line %d)' % (over, line))
    elif over < -4:
        fl.append('time: the copy ends %.1f lines before the original\'s (entered at line %d)' % (-over, line))
    c['pictures made by the hook'] += (m.pages[STATE][NEXT] - m.__dict__.get('made', m.patch.pages[STATE][NEXT])) % NMAX
    m.made = m.pages[STATE][NEXT]
    if m.nr.get(7, 0) & 3 != speed:
        fl.append('speed not restored: %d -> %d' % (speed, m.nr.get(7, 0)))
    for y in range(VIEW[1] >> 3, (VIEW[3] >> 3) + 1):       # cells of the screen that hold a figure's pixels
        for x in range(VIEW[0] >> 3, (VIEW[2] >> 3) + 1):
            f = [any(q[scr(x * 8, y * 8 + j)] != clean[model.rows[y * 8 + j - TOP] + x - LEFT] for j in range(8)) for q in (o, p)]
            c['visible colour cells checked'] += 1
            c['colour cells of the original holding a figure colour'] += f[0]
            c['visible colour cells holding a figure colour'] += f[1]
    _keep(m, p)
    m.want = want
    return fl


def colour_event(m, mem, R, c):
    """A colour step of a new scene, or the scene's own colours: the hook's loop, original and build."""
    fl, mem, pc = [], bytes(mem), R[24]
    so, o, sp_, p = _pair(m, mem, R, pc)
    m.at_line(27)
    t0 = m.now()
    end = STEP_REST if pc == STEP else SKY_REST
    step = R[3] >> 3 if pc == STEP else None
    speed = m.nr.get(7, 0) & 3
    try:
        if not _run(so, (end,)) or not _run(sp_, (end,)):
            return ['a colour step did not end']
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return ['hook crashed: %s' % str(x)[:80]]
    fl += compare(so, sp_, o, p, m)
    m.step = step
    for i in range(256):
        if m.pal.get(i) != colour(i, step):
            fl.append('colour %d of the sprites is %s in step %s' % (i, m.pal.get(i), step))
            break
    a = hwaddr.ATTR
    if o[a:a + hwaddr.ATTR_SIZE] != p[a:a + hwaddr.ATTR_SIZE]:
        fl.append('colour cells differ')
    took = (m.now() - t0) / LINE
    over = took - STEP_LINES[27]
    c['colour steps'] += 1
    c['colour steps with figures'] += m.shown() > 0
    if not -3 <= over <= 0.05:
        fl.append('time: a colour step ends %.1f lines after the original\'s' % over)
    if m.nr.get(7, 0) & 3 != speed:
        fl.append('speed not restored after a colour step')
    return fl


def off_event(m, mem, R, c):
    """The screen is wiped, or all colours go black: sprites off, everything else as the original."""
    mem, pc = bytes(mem), R[24]
    so, o, sp_, p = _pair(m, mem, R, pc)
    m.at_line(100)
    if pc == WIPE:
        o[hwaddr.SCREEN + 0x700] = p[hwaddr.SCREEN + 0x700] = 0xFF      # not-address: something to wipe
    had, end = m.shown(), WIPE_REST if pc == WIPE else BLACK_REST
    if not _run(so, (end,)) or not _run(sp_, (end,)):
        return ['the wipe did not go on']
    dead = {2, 3, 4, 5} if pc == BLACKEN else set()     # BC, DE are set anew by the next instructions
    fl = compare(so, sp_, o, p, m, [i for i in CMP if i not in dead])
    if pc == WIPE and o[hwaddr.SCREEN:hwaddr.ATTR] != p[hwaddr.SCREEN:hwaddr.ATTR]:
        fl.append('the wiped screen differs')
    if m.shown():
        fl.append('%d sprites left' % m.shown())
    m.window = None
    c['sprites taken off'] += 1
    c['sprites taken off with figures on show'] += had > 0
    return fl


def flat64(M):
    """The 64K address space of the replay's memory."""
    return bytearray(M) if len(M) == 65536 else bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


EVENTS = {DRAW: picture_event, STEP: colour_event, SKY: colour_event, WIPE: off_event, BLACKEN: off_event}


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (the original); at every event the original and the patched code from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    st = {'frame': 0, 'm': None, 'model': None}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 2000 == 0:
            progress(st['frame'], c)

    def on_pc(pc, sim):
        R, mem = list(sim.registers), flat64(sim.memory)
        if st['m'] is None:
            _ready(patch, mem)
            st['m'], st['model'] = Machine(patch), Model(patch, bytes(mem).__getitem__)
        m = st['m']
        if pc == DRAW:
            if collect and len(states) < collect and mem[COUNT] > 1 and c['pictures'] % 60 == 40:
                states.append((R, bytes(mem)))
            fl = picture_event(m, st['model'], mem, R, c)
        else:
            fl = EVENTS[pc](m, mem, R, c)
        for f in fl:
            fail(f.split(':')[0][:60], ('%04X' % pc, f[:300]))

    n, err = rzx.trace(rzx_path, set(EVENTS), on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return c, ex, states


def _ready(patch, mem):
    """The build's pages from this memory (the original's), once."""
    if not patch.pages:
        patch.prepare(bytes(mem).__getitem__)


# ---------------------------------------------------------------------------------------------
# unit cases and negative controls: what the recording does not reach
# ---------------------------------------------------------------------------------------------

def scene(rnd, mem, poses, peek, k):
    """Random records: one to four figures, every pose, both ways, every shift, every place in and past the window's sides."""
    n = 1 + (k + rnd.randrange(2)) % MAXFIG
    mem[COUNT] = mem[S('local.figures.left')] = n
    for i in range(n):
        r = RECS + RECSIZE * i
        key = poses[rnd.randrange(len(poses))]
        f = Figure(peek, key)
        mem[r + 0x0C:r + 0x0C + KEYLEN] = key
        if not key[4 + 6 * rnd.randrange(3)]:           # what lies after the last part is old: anything
            q = next((q for q in (4, 10, 16) if not key[q]), None)
            if q is not None:
                mem[r + 0x0C + q + 1:r + 0x0C + KEYLEN] = bytes(rnd.randrange(256) for _ in range(KEYLEN - q - 1))
        mirror, shift = rnd.randrange(2), rnd.randrange(4)
        lo, hi = (3 - f.col - f.cols, 3 - f.col) if mirror else (f.col, f.col + f.cols)
        # past column 37 or before -2 the plotter's byte wraps round into the window: the game never goes that far
        mem[r] = rnd.randrange(max(-1, -2 - lo), min(31, 37 - hi) + 1) & 255
        mem[r + 1] = rnd.randrange(-f.line, 113 - f.line - f.rows)
        mem[r + 2], mem[r + 4], mem[r + 5] = mirror, 0, SHIFT0 + 1 + 2 * shift
        edge = S('local.edges') + 4 * shift
        mem[r + 6], mem[r + 7] = edge & 255, edge >> 8
        mem[r + 0x22] = rnd.choice(sorted(KINDS))
    return n


def mixed(rnd, poses):
    """A figure the library cannot have: parts of several poses put together."""
    k = bytearray(poses[rnd.randrange(len(poses))])
    for q in (4, 10, 16):
        other = poses[rnd.randrange(len(poses))]
        if other[q]:
            k[q:q + 6] = other[q:q + 6]
            k[q] = (signed(k[q]) + rnd.randrange(-2, 3)) & 255 or 1
        else:
            break
    k = bytes(k)
    q = next((q for q in (4, 10, 16) if not k[q]), KEYLEN)
    return k[:q] + bytes(KEYLEN - q)


def _at(R, pc, **regs):
    q = list(R)
    q[24] = pc
    for i, v in regs.items():
        q[int(i[1:])] = v
    return q


def unit_tests(patch, states, cases=16):
    """Random scenes at all speeds with the library and with pictures the hook makes; the library's end; colour steps; both ways
    the sprites go off."""
    import random
    u = collections.Counter()

    def ok(name, fl):
        u['%s %s' % (name, 'ok' if not fl else 'FAIL!')] += 1
        if fl:
            u['why ' + ('%s: %s' % (name, fl[0]))[:200]] = 1
    if not states:
        return u
    R0, mem0 = states[0]
    _ready(patch, mem0)
    base, rnd, c = bytearray(mem0), random.Random(1988), collections.Counter()
    base[S('local.colour.step')] = 0x64             # not-address: the scene's colours are complete
    peek = bytes(base).__getitem__
    library = [k for k in patch.poses if parts_of(k)]
    for k in range(cases):
        m, model = Machine(patch), Model(patch, peek)
        m.set_speed(k & 3)
        for again in range(2):          # the second picture must also take the first one's sprites off
            mem = bytearray(base)
            n = scene(rnd, mem, library, peek, k)
            fl = picture_event(m, model, mem, R0, c, None if not k & 3 else 252)
            ok('scenes of %d, speed %d' % (n, k & 3), [f for f in fl if not (k & 3 and f.startswith('time'))])
        for i in range(1, 8):
            ok('colour steps', [f for f in colour_event(m, mem, _at(R0, STEP, r0=4, r3=i * 8), c) if not (k & 3 and f.startswith('time'))])
            fl = picture_event(m, model, mem, R0, c, None if not k & 3 else 252)
            ok('a scene in a colour step', [f for f in fl if not (k & 3 and f.startswith('time'))])
            if i > 1 + k % 4:
                break
        ok('the scene\'s own colours', [f for f in colour_event(m, mem, _at(R0, SKY, r0=4, r3=0x28), c) if not (k & 3 and f.startswith('time'))])
        ok('a scene after the steps', [f for f in picture_event(m, model, mem, R0, c, 252) if not (k & 3 and f.startswith('time'))])
        ok('the screen wiped', off_event(m, mem, _at(R0, WIPE), c))
        ok('a scene after the wipe', [f for f in picture_event(m, model, mem, R0, c, 252) if not (k & 3 and f.startswith('time'))])
        ok('all colours black', off_event(m, mem, _at(R0, BLACKEN), c))
    # figures the library does not have: the hook makes them; then the library runs over its end
    own = Patch(prof=patch.prof, outline=patch.outline, rabbit=patch.rabbit, cmap={}, poses=library[:NMAX - 18] * (len(library) >= 2) + [])
    seen = set(own.poses)
    while len(own.poses) < NMAX - 18:
        q = mixed(rnd, library)
        if q not in seen and Figure(peek, q).rows <= 60:
            own.poses.append(q)
            seen.add(q)
    own.prepare(peek)
    m, model = Machine(own), Model(own, peek)
    for k in range(cases):
        fresh = []
        while len(fresh) < 3:
            q = mixed(rnd, library)
            if q not in seen and Figure(peek, q).rows <= 60:
                fresh.append(q)
                seen.add(q)
        mem = bytearray(base)
        scene(rnd, mem, fresh, peek, k)
        fl = picture_event(m, model, mem, R0, c)
        ok('figures made by the hook', [f for f in fl if not f.startswith('time')])
        hi = m.pages[STATE][HI]
        at = (m.pages[STATE][NEXT] - 1 - m.pages[STATE][FIRST]) % (NMAX - m.pages[STATE][FIRST]) + m.pages[STATE][FIRST]
        key = bytes(m.pages[INDEX][32 * at:32 * at + KEYLEN])
        f = Figure(peek, key, None, own.outline)
        same = bytes(m.pages[INDEX][32 * at + KEYLEN:32 * at + KEYLEN + 4]) == f.meta() and \
            bytes(m.pages[LIB + (at >> 2)][(at & 3) * ENTRY:(at & 3) * ENTRY + ENTRY]) == f.entry() and hi <= NMAX
        ok('the hook\'s pictures equal the build\'s', [] if same else ['entry %d differs' % at])
    u['unit: pictures made by the hook'] = c['pictures made by the hook']
    u['unit: most sprites shown'] = c['most sprites shown']
    for k in c:
        if k.startswith('shown: '):
            u['unit ' + k] = c[k]
    return u


NEGATIVES = {   # name: (block, symbol, offset, bytes)
    'the sprites not changed': ('page', 'h_copy.negs', 0, b'\x00\x00\x00'),
    'changed while the beam is on the window': ('page', 'h_copy.negb', 1, b'\x01'),
    'the original\'s time not waited out': ('page', 'h_copy.negt', 0, b'\x00\x00\x00'),
    'the figures not put into the buffer afterwards': ('page', 'h_copy.negf', 0, b'\x00\x00\x00'),
    'mirrored figures one pixel off': ('page', 'h_place.negm', 1, None),
    'the player in his kind\'s colour': ('page', 'h_place.negp', 0, b'\x00\x00'),
    'colours not stepped': ('page', 'neg_pal', 0, b'\xC9\x00\x00'),
    'sprites left on a wiped screen': ('rom', 'e_wipe.off', 3, b'\x01'),
    'sprites left on black': ('rom', 'e_black', 3, b'\x01'),
    'R one off': ('rom', 'neg_r', 1, None),
    'the plotter not silent': None,
    'no outline': None,
    'a wrong picture in the library': None,
}


def _broken(patch, what):
    import copy
    kw = {'outline': patch.outline, 'rabbit': patch.rabbit, 'cmap': patch.cmap}
    if what == 'the plotter not silent':
        return Patch(prof=patch.prof, silent=False, **kw)
    if what in ('no outline', 'a wrong picture in the library'):
        q = Patch(prof=patch.prof, **kw)
        base = q.prepare

        def prepare(peek):
            base(peek)
            if what == 'no outline':
                r = Patch(prof=patch.prof, outline=False, rabbit=patch.rabbit, cmap=patch.cmap).prepare(peek)
                q.pages = r.pages
            else:
                q.pages = {k: v[ENTRY:] + v[:ENTRY] if k >= LIB else v for k, v in q.pages.items()}
            return q
        q.prepare = prepare
        return q
    block, sym, off, new = NEGATIVES[what]
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    b = bytearray(bytes.fromhex(h[block]))
    o = int(h['syms'][sym], 16) - (ROM_ORG if block == 'rom' else 0) + off
    new = bytes([b[o] + 1 & 127]) if new is None else new
    b[o:o + len(new)] = new
    h[block] = b.hex().upper()
    return Patch(prof=prof, **kw)


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

VIS_METHOD = 'every cell of the window on the ULA screen after each copy, original and build, against the scenery in the buffer'
FIRST_FRAMES = 1300             # the first pictures with two figures lie in it


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (figures from the game\'s own records at the copy of its buffer, shown as sprites; scenery on the ULA)' % ENGINE)
    ok, patches = build(z80, out, name, say)
    patch = patches[0][2]
    say('Colours   : rabbit %s; %s; lines black, ring dark white' % (NAMES[patch.rabbit], ', '.join(sorted({'%s %s' % (n, NAMES[k]) for n, k in KINDS.values()}))))
    outcomes, quick = {}, getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not states:                  # a shorter request still proves the hooks
            c, ex, states = verify(patch, r, stop=FIRST_FRAMES, collect=2)
            fails.update({k: v for k, v in c.items() if k.endswith('!')})
        if not states or not c['sprite pixels compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, states)
        for w in [k[4:] for k in u if k.startswith('why ')][:5]:
            say('            %s' % w)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('why ')))
        if i == 0:
            for label, menu, p in patches[1:]:
                uo = unit_tests(p, states, 4)
                uf = {k: v for k, v in uo.items() if k.endswith('FAIL!')}
                say('Option    : %s: %d cases -> %s' % (menu, sum(v for k, v in uo.items() if k.endswith(' ok')), 'IDENTICAL' if not uf else 'FAILED %s' % str(uf)[:300]))
                fails.update({'%s: %s' % (menu, k): v for k, v in uf.items()})
            for n, p in negative_patches(patch):
                outcomes[n] = any(k.endswith('FAIL!') for k in unit_tests(p, states, 3))
            missed = [n for n, hit in outcomes.items() if not hit]
            say('Negative  : %d of %d broken builds caught%s' % (len(outcomes) - len(missed), len(outcomes), '; MISSED %s' % ', '.join(missed) if missed else ''))
            vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible colour cells checked'], c['visible colour cells holding a figure colour'],
                                     c['colour cells of the original holding a figure colour'], 'no figure in the run')
            if vc.get('status') == 'fail':
                fails['visible colour cells: %s' % vc.get('why')] = 1
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d pictures, %d figures (%d sprite pixels), %d colour steps, sprites taken off %d times, at most %d '
            'sprites, %d pictures made by the hook -> %s' % (
                os.path.basename(str(r)), c['frames'], c['pictures'], c['figures shown'], c['sprite pixels compared'], c['colour steps'],
                c['sprites taken off'], c['most sprites shown'], c['pictures made by the hook'], 'IDENTICAL' if not fails else 'FAILED %s' % str(fails)[:600]))
        say('Pace      : the copy ends with the original\'s, at most %d lines before it, %d times later' % (
            c['copy: lines ahead of the original at most'], c['copies later than the original']))
        for k in sorted(c):
            if k.startswith(('shown: ', 'visible', 'colour cells')):
                say('            %s: %d' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
        ok = ok and all(outcomes.values())
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


NAMES = {WHITE: 'dark white', BRIGHT: 'bright white', YELLOW: 'bright yellow', CYAN: 'bright cyan', RED: 'bright red', GREEN: 'bright green',
         MAGENTA: 'magenta'}
