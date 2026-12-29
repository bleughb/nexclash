"""Impossaball (Hewson, 1987, 48K) - engine 'impossaball': the ball, the objects and the ladders as hardware sprites.
Facts and design: games/impossaball.md; hooks: asm/impossaball_hooks.asm; the game's places: docs/sites/impossaball.json
("register": true; no game address stands in this module).

Each pass the game draws floor, ladders, objects and ball from back to front into a buffer and copies it to the screen. The build
leaves the figures out of the buffer, notes them in the same order and shows them all at once as sprites while the beam is above
the picture. The game's logic never reads the buffer. A figure is a line drawing whose body is the paper: here the body has the
figure's own colour, the lines are black, the surround is one pixel wide.
"""
import collections
import copy
import json
import os

from . import enginekit, figoutline, hwaddr, runchecks, scenerypaint, sitetable

ENGINE = 'impossaball'
T = sitetable.load(ENGINE)
S = T.site
_HERE = os.path.dirname(os.path.abspath(__file__))

PAGE, RAM = 0x2000, hwaddr.BANK_SIZE    # not-address: an 8K page
ROM_ORG, ROM_END = 0x386E, 0x3D00       # not-address: the free block of the 48K ROM; no code from its end on (docs/BRIEFING.md C2)
SETUP_ORG = 0xD000                      # not-address: the loader stub's setup origin
TAIL = 0x5C80                           # not-address: system variables that neither the game nor the ROM's interrupt uses
HOOK_BANK = 12                          # pages 24 (the alt ROM image's source) and 25 (the hooks' page, at slot 0)
ALT_PAGE, HPAGE = 24, 25                # not-address
PIC_BANK, PIC_PAGES = 13, 4             # the pictures' patterns, pages 26 to 29
L2_BANK = 15                            # the curtain: Layer 2, pages 30 to 35
SEVEN, IMGS, OWNER, LIST, VARS, RTAB = 0x800, 0x900, 0x1000, 0x1100, 0x1400, 0x1500   # not-address: in the hooks' page
V_CNT, V_SHOWN, V_LOST = VARS + 0x24, VARS + 0x25, VARS + 0x29
SPECTRUM = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
BLACK, WHITE = 8, 7                     # palette values: 1-7 the Spectrum inks, 8 black, 9-15 bright
# one fixed colour a kind: cylinders and rings green, spiked posts magenta, plates and poles cyan, flames red (all bright). Two levels have a
# yellow wall, one a red one: the cylinders stand clear of all eight
KINDS = (('cylinder', range(0, 5), 12), ('spikes', (5,), 11), ('plate', (6, 7), 13), ('pole', (8,), 13), ('flame', (9, 10, 11), 10),
         ('ring', (12,), 12))
BALL_COLOUR, LADDER_COLOUR = 15, 15     # both bright white; the ball as level 1 shows it (notes: `Player colour`)
NREC, NALT, NBALL, NLADDER = 64, 16, 18, 2
OBJ_OWN = 275                           # T a hook in place of a plotter spends outside its window
LINE = 33                               # bytes a line of the buffer
TOP = 16                                # its first line on the screen
LINES = 128

COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', 'impossaball_colours.json')     # a painting read back; none yet
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': 'docs/profiles/impossaball_colours.json', 'clear': False,
            'note': 'Impossaball colour map (docs/COLOURS.md): key = mask byte of a graphics pair (hex address, check = its value), bit = '
                    'pixel; a painted body pixel takes the Spectrum colour given (dark blue shows as bright blue), the rest keep the figure\'s'}
scenery_map = scenerypaint.ula_map

START, OBJECT, BALL, LADDER = S('local.pass.head'), S('local.object.draw'), S('local.ball.draw'), S('local.ladder.draw')
COMMIT, HIDE, OPEN = S('local.copy.second'), S('local.window.empty'), S('local.open.cell')
WINDOW = [(row, col) for row in range(1, 19) for col in range(1, 31)]    # the colour cells a level's start opens
JP = {START: 'e_start', OBJECT: 'e_object', BALL: 'e_ball', LADDER: 'e_ladder', COMMIT: 'e_commit', HIDE: 'e_hide', OPEN: 'e_open'}
ON = {OBJECT: S('local.object.on'), BALL: S('local.ball.on'), LADDER: S('local.ladder.on')}
DRAWN, BUF = S('local.pass.drawn'), S('local.buffer')
BUF_END = BUF + LINE * LINES
INTERIORS = tuple(a + k for a in JP for k in (1, 2))
CMP = (10, 11, 12, 14, 15, 26, 27)      # at the end of a drawn pass: IY, SP, I, R, IFF, IM; every other register is loaded anew behind it


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_impossaball(snap):
    return T.accepts(snap)


# ---------------------------------------------------------------------------------------------
# the pictures
# ---------------------------------------------------------------------------------------------

def _w(get, a):
    return get(a) | get(a + 1) << 8


def record(peek, n):
    a = _w(peek, S('local.object.table')) + 7 * n
    return dict(at=a, groups=peek(a), floor=peek(a + 1), ceiling=peek(a + 2), rows=_w(peek, a + 4), g=peek(a + 6))


def kind_of(peek, n):
    """The object type whose table names record n."""
    a = S('local.object.table') + 2
    return next(t for t in range(13) for k in range(8) if peek(a + 8 * t + k) == n)


def pairs(peek, at, rows, groups, width, up=False):
    """{(x, y): (value, mask byte's address, bit)} of a masked graphic: groups of rows, each repeated as its list says; value 1 a
    line (data set), 0 the body (mask and data clear)."""
    out, y = {}, 0
    for g in range(groups):
        for _ in range(peek(rows + g)):
            for i in range(width):
                mask, data = peek(at + 2 * i), peek(at + 2 * i + 1)
                for b in range(8):
                    if (data | ~mask) >> (7 - b) & 1:
                        out[8 * i + b, y] = (data >> (7 - b) & 1, at + 2 * i, b)
            y += -1 if up else 1
        at += 2 * width
    return out


def object_at(peek, n, alt, shift=0):
    """(address, bytes a row) of an object's graphic."""
    a = S('local.gfx.index') + 3 * (8 * (record(peek, n)['g'] + alt) + shift)
    return S('local.gfx.data') + _w(peek, a), peek(a + 2)


def ball_at(peek, a):
    """(address, bytes a row, repeat list, groups) of the ball's size a (twice the step)."""
    steps, base = S('local.ball.steps'), S('local.ball.index')
    return base + _w(peek, base + a), 2 if a < 0x18 else 4, S('local.ball.lists') + peek(steps + a), peek(steps + a + 1)


def ladder_of(near):
    q = 'near' if near else 'far'
    return S('local.ladder.rows_' + q), S('local.ladder.list_' + q), 5 if near else 3


def graphic(peek, img):
    """The pixels of picture img (0-63 records, 64-79 second pictures of 48-63, 80-97 the ball, 98 far, 99 near ladder)."""
    if img < NREC + NALT:
        n, alt = (img, 0) if img < NREC else (img - NALT, 1)
        r = record(peek, n)
        at, width = object_at(peek, n, alt)
        return pairs(peek, at, r['rows'], r['groups'], width)
    if img < NREC + NALT + NBALL:
        at, width, rows, groups = ball_at(peek, 2 * (img - NREC - NALT))
        pix = pairs(peek, at, rows, groups, width)
        return pix if width == 2 else {(x - 8, y): v for (x, y), v in pix.items()}
    at, rows, groups = ladder_of(img - NREC - NALT - NBALL)
    pix = pairs(peek, at, rows, groups, 4)
    high = 1 + max(y for x, y in pix)
    return {(x, y + high * k): v for (x, y), v in pix.items() for k in range(16 // high)}


def load_colours(path=None):
    """The colour map a build loads ($NEXCLASH_COLOURS, else COLOURS); {} when there is none."""
    from .recolour import build_colours_path
    p = path or build_colours_path(COLOURS)
    if not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return d.get('map', d) if isinstance(d, dict) else {}


def picture(peek, img, cmap=None, outline=True):
    """{(x, y): palette value}: the body 1 (the row's colour), lines black. Of the game's surround only the pixels beside, above or
    below the body stay (none without the outline); lines inside always do. Between a ladder's rungs the game sets every pixel (the
    wall's colour): there only the line at the wood stays, the rest is a hole. Its rungs repeat, so its edge has no top or foot."""
    pix = graphic(peek, img)
    body = {p for p, v in pix.items() if not v[0]}
    out = {}
    ladder = img >= NREC + NALT + NBALL
    for p, (line, at, bit) in pix.items():
        if not line:
            e = (cmap or {}).get('%04X' % at)
            v = e[2][bit] if e and e[0] == peek(at) else 0
            out[p] = (9 if v == 1 else v) or 1
            continue
        near = [(p[0] + dx, p[1] + dy) for dx, dy in figoutline.NEAR4]
        edge = any(q not in pix and not (ladder and q[1] in (-1, 16)) for q in near)
        if any(q in body for q in near) if ladder and not edge else not edge or outline and any(q in body for q in near):
            out[p] = BLACK
    return out


def tiles(pix):
    """(dx, dy, columns, rows, patterns) of a picture's sprites."""
    x0, y0 = min(p[0] for p in pix), min(p[1] for p in pix)
    cols, rows = (max(p[0] for p in pix) - x0 + 16) // 16, (max(p[1] for p in pix) - y0 + 16) // 16
    t = bytearray(128 * cols * rows)
    for (x, y), v in pix.items():
        i, j = x - x0, y - y0
        t[128 * (j // 16 * cols + i // 16) + j % 16 * 8 + i % 16 // 2] |= v << (0 if i & 1 else 4)
    return x0, y0, cols, rows, bytes(t)


# ---------------------------------------------------------------------------------------------
# the original's times: its plotters run once each on these graphics
# ---------------------------------------------------------------------------------------------

def _time(ram, pc, regs, stack, mem):
    from skoolkit import CSimulator
    from .build import rom48
    m = bytearray(rom48()) + bytearray(ram)
    for a, v in mem.items():
        m[a] = v
    sp, end = 0xFF80, 0x5B00                            # not-address: a stack and a return of its own
    for k, v in enumerate(list(stack) + [end]):
        m[sp + 2 * k:sp + 2 * k + 2] = v.to_bytes(2, 'little')
    sim = CSimulator(m, None)
    R = sim.registers
    for i, v in regs.items():
        R[i] = v
    R[12], R[15], R[25] = sp, 0, 0
    sim.run(pc, end)
    return R[25], R[15] & 0x7F


def times(peek):
    """[(time below the threshold, threshold shift, time from it on, [what R gains, by shift])] in T, for each picture.
    A ladder: (unshifted, -, T a shift, the same)."""
    ram = bytearray(peek(a) for a in range(RAM, 0x10000))
    for name in T.sites:                                # the game's own code again, where peek reads a build
        if not name.startswith('local.gfx') and T.expected(name):
            ram[S(name) - RAM:S(name) - RAM + len(T.expected(name))] = T.expected(name)
    out = []
    for img in range(NREC + NALT):
        n, alt = (img, 0) if img < NREC else (img - NALT, 1)
        a = record(peek, n)['at']
        t = [_time(ram, OBJECT, {8: a >> 8, 9: a & 255, 2: s}, [BUF + 40 * LINE], {S('local.ceiling'): 0, S('local.alternate'): 255 * alt}) for s in range(8)]
        thr = next((s for s in range(1, 8) if abs(t[s][0] - t[0][0]) > 50), 8)
        out.append((t[0][0], thr, t[min(thr, 7)][0], [q[1] for q in t]))
    for a in range(0, 2 * NBALL, 2):
        at, width, rows, groups = ball_at(peek, a)
        t, r = _time(ram, BALL, {0: a, 3: groups, 4: rows >> 8, 5: rows & 255, 6: at >> 8, 7: at & 255, 22: BUF >> 8, 23: 0}, [], {})
        out.append((t, 8, t, [r] * 8))
    for near in (0, 1):
        t = [_time(ram, LADDER, {2: s, 6: BUF >> 8, 7: BUF & 255}, [], {S('local.ladder.nearer'): near}) for s in range(8)]
        out.append((t[0][0], 8, (t[7][0] - t[0][0]) // 7, [q[1] for q in t]))
    return out


def colour_of(peek, img):
    if img < NREC + NALT:
        t = kind_of(peek, img if img < NREC else img - NALT)
        return next(c for name, ts, c in KINDS if t in ts)
    return BALL_COLOUR if img < NREC + NALT + NBALL else LADDER_COLOUR


def tables(peek, cmap=None, outline=True):
    """(number table, picture records, what R gains, pattern pages)."""
    seven = bytearray(256)
    for n in range(NREC):
        seven[record(peek, n)['at'] & 255] = n
    recs, pages, gains = bytearray(), [bytearray()], bytearray()
    base = lambda y: BUF - 1 + LINE * y & 255                   # noqa: E731
    for img, (t1, thr, t2, gain) in enumerate(times(peek)):
        gains += bytes(gain)
        dx, dy, c, r, pats = tiles(picture(peek, img, cmap, outline))
        if len(pages[-1]) + len(pats) > PAGE:
            pages.append(bytearray())
        yf = yc = bf = bc = 0
        units = lambda t: ((t - OBJ_OWN) // 14).to_bytes(2, 'little')           # noqa: E731
        if img < NREC + NALT:
            q = record(peek, img if img < NREC else img - NALT)
            yf, bf = 32 + TOP + q['floor'] + dy, base(q['floor'])
            yc, bc = 32 + TOP + q['ceiling'] - dy - 15, base(q['ceiling'])      # mirrored: the first row of sprites is the lowest
        elif img < NREC + NALT + NBALL:
            yf = 32 + TOP + dy
        else:
            y = 0 if img == NREC + NALT + NBALL + 1 else 32
            yf, bf, thr = 32 + TOP + y + dy, base(y), round(t2 / 14)
        recs += bytes([2 * PIC_BANK + len(pages) - 1, len(pages[-1]) // 128, r << 4 | c, dx + 32, yf & 255, yc & 255, bf, bc,
                       colour_of(peek, img) << 4, thr]) + units(t1) + units(t2) + b'\xFF\0'
        pages[-1] += pats
    return bytes(seven), bytes(recs), bytes(gains), [bytes(p.ljust(PAGE, b'\0')) for p in pages]


def colour_identity(peek):
    import hashlib
    h = hashlib.md5()
    for img in range(NREC + NALT + NBALL + NLADDER):
        h.update(repr(sorted((p, v[0]) for p, v in graphic(peek, img).items())).encode())
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'impossaball-gfx-1: %04X mask byte of a pair, bit = pixel',
            'inputs': h.hexdigest(), 'geometry': None}


# ---------------------------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Impossaball ball, objects, ladders -> hardware sprites (alt ROM; noted instead of drawn, shown with the copy)'

    def __init__(self, prof=None, colours=None, outline=True):
        self.prof = prof or load_profile()
        self.cmap = load_colours() if colours is None else colours
        self.outline = outline
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.page_code = bytes.fromhex(h['rom']), bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = SETUP_ORG
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True         # the title tune's notes
        self.tail_addr = TAIL
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = self.rom = bytes(rom48())
        if self.altrom[1] > ROM_END or any(b != 0xFF for b in rom[ROM_ORG:self.altrom[1]]):
            raise ValueError('the hooks do not fit the free block of the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[ROM_ORG - PAGE:ROM_ORG - PAGE + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, None, b'\xC3' + self.syms[s].to_bytes(2, 'little')) for a, s in JP.items()]
        self.extra_banks, self.hook_page_data = {}, b''

    def prepare(self, peek):
        seven, recs, gains, pages = tables(peek, self.cmap, self.outline)
        hp = bytearray(PAGE)
        for a, b in ((0, self.page_code), (SEVEN, seven), (IMGS, recs), (OWNER, b'\xFF' * 128), (RTAB, gains)):
            hp[a:a + len(b)] = b
        self.hpage = bytes(hp)
        self.extra_banks = {HOOK_BANK: self.page + self.hpage}
        pages += [bytes(PAGE)] * max(PIC_PAGES - len(pages), len(pages) & 1)    # as many in every variant: they are options of one build
        for k in range(0, len(pages), 2):
            self.extra_banks[PIC_BANK + k // 2] = pages[k] + pages[k + 1]
        curtain = bytearray(b'\2' * (3 * RAM))          # see-through outside the window; its cells 0: shut in front of the first level
        for row, col in WINDOW:
            for y in range(8 * row, 8 * row + 8):
                curtain[256 * y + 8 * col:256 * y + 8 * col + 8] = bytes(8)
        for k in range(3):
            self.extra_banks[L2_BANK + k] = bytes(curtain[RAM * k:RAM * (k + 1)])
        return self

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Impossaball patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:             # the converter's snapshot has no machine field: the table reads this 48K view
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Impossaball dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.prepare(View.memory.__getitem__)
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])


def recolour(nex, cmap):
    """A build's bytes with another colour map: the pattern banks only. -> (nex, info)."""
    from .recolour import banks, nex_peek, splice
    have, peek, p = banks(nex), nex_peek(nex), Patch(colours=cmap)
    for a, old, new in p.sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError('patch site 0x%04X does not hold this build\'s hook' % a)
    p.prepare(peek)
    if have.get(HOOK_BANK) != p.extra_banks[HOOK_BANK]:
        raise ValueError('alt ROM image / hook code differs from this version\'s')
    out, changed = splice(nex, {b: d for b, d in p.extra_banks.items() if PIC_BANK <= b < L2_BANK})
    return out, {'banks changed': changed}


VARIANTS = (('sprites', 'Sprites   ', {}), ('nooutline', 'No outline', {'outline': False}))


def _convert(z80, path, patch, say, label):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    conv = zt.convert(z80, path, TAIL, True, quiet=True, patch=patch, keep_printer_buffer=True)
    span = (conv[1], conv[1] + len(conv[2]))
    bad = check(path, z80, patch, span) + check(path, z80, patch, span, nexload=True)
    say('%s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return not bad


def build(z80, out, name, say=print):
    ok = _convert(z80, os.path.join(out, name + '.nex'), None, say, 'Plain     ')
    for suffix, label, kw in VARIANTS:
        ok = _convert(z80, os.path.join(out, '%s_%s.nex' % (name, suffix)), Patch(**kw), say, label) and ok
    return ok, Patch()


# ---------------------------------------------------------------------------------------------
# the patched machine beside the original
# ---------------------------------------------------------------------------------------------

STUB_SP = 0xFFF0                # not-address: the stack of the verifier's own machine for the setup run
CLIP = (8, 247, TOP, TOP + LINES - 1)
ODD = 4                         # records 34 and 38 lack one pixel in the game's graphic for shift 6


def _run(sim, stop, limit=400000):
    """To PC = stop. -> False at the limit."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    for _ in range(limit):
        pc = R[24]
        if pc == stop:
            return True
        ops[mem[pc]]()
    return False


def _model():
    from .hooklib import NextModel

    class Nm(NextModel):
        """The Next model, with the palette, the clip window and the attribute registers that go on to the next sprite."""
        def __init__(self, *a, **k):
            self.pal, self.at, self.clip, self.paging, self.pals = [0] * 256, [0, 0], [0, 255, 0, 191], None, {k: [0] * 256 for k in range(8)}
            NextModel.__init__(self, *a, **k)

        def nextreg(self, reg, v):
            if reg == 0x40:
                self.at[0] = v
            elif reg == 0x41:
                self.pals[self.nr[0x43] >> 4 & 7][self.at[0]] = v
                self.pal = self.pals[2]                 # the sprites'
                self.at[0] = (self.at[0] + 1) & 255
            elif reg == 0x1C and v & 2:
                self.at[1] = 0
            elif reg == 0x19:
                self.clip[self.at[1]] = v
                self.at[1] = (self.at[1] + 1) & 3
            elif self.paging and reg in (hwaddr.NR_MMU0, hwaddr.NR_MMU0 + 1):
                self.paging(reg - hwaddr.NR_MMU0, v)
            if 0x75 <= reg <= 0x79:
                self._attr(self.aidx, reg - 0x75, v)
                self.aidx = (self.aidx + 1) & 127
            else:
                NextModel.nextreg(self, reg, v)
    return Nm


class Machine:
    """The patched Next: its registers and sprites (nm), the hooks' page, the alt ROM."""

    def __init__(self, patch):
        from .sk import _rw_simulator
        self.patch, self.start, self.Sim = patch, 0.0, _rw_simulator()
        self.low = [bytes(patch.rom[:PAGE]), patch.page]
        self.own = bytearray(patch.hpage)
        self.l2 = bytearray(b''.join(patch.extra_banks[L2_BANK + k] for k in range(3)))
        self.mapped = [None, None]
        mem = bytearray(65536)
        mem[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
        nm = self.nm = _model()(self.Sim(mem, {}), speed=0)
        sim = self.Sim(mem, {'SP': STUB_SP, 'PC': SETUP_ORG})
        self.bind(sim)
        mem[STUB_SP], mem[STUB_SP + 1] = 0xFE, 0xFF
        if not _run(sim, 0xFFFE, 200000):               # not-address: the return word above
            raise ValueError('setup does not return')
        nm.events, nm.paging = [], self.page
        self.mem = bytearray(65536)
        self.sim = self.Sim(self.mem, {})

    def page(self, slot, v):
        mem, lo = self.mem, slot * PAGE
        if self.mapped[slot] == HPAGE:
            self.own[:] = mem[lo:lo + PAGE]
        elif self.mapped[slot] and self.mapped[slot] >= 2 * L2_BANK:
            a = (self.mapped[slot] - 2 * L2_BANK) * PAGE
            self.l2[a:a + PAGE] = mem[lo:lo + PAGE]
        self.mapped[slot] = None if v == 0xFF else v
        if v == 0xFF:
            mem[lo:lo + PAGE] = self.low[slot]
        elif v == HPAGE:
            mem[lo:lo + PAGE] = self.own
        elif v >= 2 * L2_BANK:
            mem[lo:lo + PAGE] = self.l2[(v - 2 * L2_BANK) * PAGE:(v - 2 * L2_BANK + 1) * PAGE]
        else:
            b, k = divmod(v, 2)
            mem[lo:lo + PAGE] = self.patch.extra_banks[b][k * PAGE:(k + 1) * PAGE]

    def bind(self, sim):
        from .z80n import install
        from skoolkit.simutils import T as TREG
        nm = self.nm
        nm.real, nm.sim, nm.R, nm.t_last = self.start, sim, sim.registers, sim.registers[TREG]
        install(sim, nm.nextreg)
        sim.set_tracer(nm)

    def run(self, ram, R, stop, limit=250000):
        """The patched code from this state of the original (ram: its 48K). -> problems"""
        mem = self.mem
        mem[RAM:] = ram
        mem[:RAM] = self.low[0] + self.low[1]
        for a, old, new in self.patch.sites:
            mem[a:a + len(new)] = new
        for i, v in enumerate(R):
            self.sim.registers[i] = v
        self.bind(self.sim)
        from .z80n import Z80NError
        try:
            fl = [] if _run(self.sim, stop, limit) else ['the build did not come to %04X, stands at %04X' % (stop, self.sim.registers[24])]
        except (Z80NError, IndexError) as e:            # a broken build run into data (the negative controls)
            fl = ['the build ran wild: %s' % e]
        if self.mapped != [None, None]:
            fl.append('the ROM not back at slots 0 and 1')
            for k in (0, 1):
                if self.mapped[k] is not None:
                    self.page(k, 0xFF)
        return fl

    def curtain(self):
        """None: no Layer 2 on the screen, the sprites in front; else the closed cells of the window. A fault: a text."""
        nr, pal = self.nm.nr, self.nm.pals[5 if self.nm.nr[0x43] & 4 else 1]
        if not nr[0x69] & 0x80:
            return None if nr[0x15] & 0x1C == 0 else 'the layers stay in the curtain\'s order'
        if nr[0x15] & 0x1C != 4 or nr[0x12] != L2_BANK or nr[0x14] != 0xE3:             # not-address: register values
            return 'Layer 2 is on, but not as a curtain'
        out, l2, none = set(), self.l2, [nr[0x14]] * 8
        for y in range(192):
            for col in range(32):
                p = [pal[v] for v in l2[256 * y + 8 * col:256 * y + 8 * col + 8]]
                if p != none:
                    if p != [0] * 8:
                        return 'a cell of the curtain is neither open nor black: line %d' % y
                    out.add((y // 8, col, y % 8))
        cells = {q[:2] for q in out}
        return cells if len(out) == 8 * len(cells) else 'cells of the curtain half open'

    def sprites(self):
        """The sprites on show, back to front: [(x, y, mirrored, palette row, pattern bytes)], screen places."""
        nm, out = self.nm, []
        for a in nm.attrs:
            if a[3] & 0x80:
                p = (a[3] & 63) * 256 + (a[4] >> 6 & 1) * 128
                out.append((a[0] + (a[2] & 1) * 256 - 32, a[1] - 32, a[2] >> 2 & 1, a[2] >> 4, bytes(nm.pattern[p:p + 128])))
        return out


class Pass:
    """What the original draws in one pass: the figures in their order, with their places on the screen."""

    def __init__(self, peek):
        self.peek, self.figs, self.pix = peek, [], {}

    def note(self, pc, R, ram):
        get = lambda a: ram[a]                                  # noqa: E731
        up = 0
        if pc == OBJECT:
            a, sp = R[8] << 8 | R[9], R[12]
            n = (a - _w(get, S('local.object.table'))) // 7
            alt = n >= 48 and get(S('local.alternate')) != 0
            img, up = n + (NALT if alt else 0), get(S('local.ceiling'))
            y, col = divmod(_w(get, sp) - BUF + 3, LINE)        # a figure may begin up to two bytes left of the buffer's line
            x = 8 * (col - 3) + 8 + R[2]
        elif pc == BALL:
            img = NREC + NALT + R[0] // 2
            y, col = divmod((R[22] << 8 | R[23]) - BUF, LINE)
            x = 8 * col + 8
        else:
            near = get(S('local.ladder.nearer'))
            img = NREC + NALT + NBALL + (near != 0)
            y, col = divmod((R[6] << 8 | R[7]) - BUF + 3, LINE)
            x = 8 * (col - 3) + 8 + R[2]
        self.figs.append((img, x, y + TOP, up))

    def places(self):
        """(picture, x, y, mirrored) of every image to be shown: a ladder is several."""
        for img, x, y, up in self.figs:
            for k in range({NREC + NALT + NBALL: 4, NREC + NALT + NBALL + 1: 8}.get(img, 1)):
                yield img, x, y + 16 * k, up

    def composed(self, floor):
        """The buffer's picture with the original's figures laid over the bare floor: lines set, bodies clear."""
        b = bytearray(floor)
        for img, x, y, up in self.places():
            if img not in self.pix:
                self.pix[img] = graphic(self.peek, img)
            for (i, j), v in self.pix[img].items():
                q, r = x + i - 8, y - TOP + (-j if up else j)
                if 0 <= q < 240 and 0 <= r < LINES:
                    a, bit = LINE * r + q // 8, 0x80 >> q % 8
                    b[a] = b[a] | bit if v[0] else b[a] & ~bit
        return bytes(b)


def shown(buf):
    """The 30 bytes of each line that the copy takes."""
    return b''.join(buf[LINE * r:LINE * r + 30] for r in range(LINES))


class Pair:
    """The original's state at the head of a pass, run on by the original and by the build to the point where the pass is drawn, and
    the build's commit after it."""

    def __init__(self, patch, peek):
        self.m, self.patch, self.peek, self.c, self.cache, self.pix = Machine(patch), patch, peek, collections.Counter(), {}, {}

    closed = None                               # the cells of the window still black at a level's start

    def tiles(self, img):
        if img not in self.cache:
            self.cache[img] = tiles(picture(self.peek, img, self.patch.cmap, self.patch.outline))
        return self.cache[img]

    def wanted(self, p):
        out = []
        for img, x, y, up in p.places():
            dx, dy, c, r, pats = self.tiles(img)
            for j in range(r):
                for i in range(c):
                    k = j * c + i
                    out.append((x + dx + 16 * i, y - dy - 16 * j - 15 if up else y + dy + 16 * j, up, colour_of(self.peek, img), pats[128 * k:128 * k + 128]))
        return out

    def original(self, ram, R, skip=False):
        """(RAM, T, figures) at the end of the drawing; skip: the figures left out."""
        from skoolkit import CSimulator
        mem = bytearray(self.patch.rom) + bytearray(ram)
        if skip:
            for a, call in ((OBJECT, b'\xE1\xC9'), (BALL, b'\xC9'), (LADDER, b'\xC9')):
                mem[a:a + len(call)] = call
        sim = CSimulator(mem, None)
        for i, v in enumerate(R):
            sim.registers[i] = v
        p, t0, regs = Pass(self.peek), sim.registers[25], sim.registers
        p.pix = self.pix
        if skip:
            sim.run(R[24], DRAWN)
        else:
            sim.run(regs[24])
            stops = {OBJECT, BALL, LADDER, DRAWN}
            _until(sim, stops)
            while regs[24] != DRAWN:
                p.note(regs[24], list(regs), sim.memory)
                sim.run(regs[24])
                _until(sim, stops)
        return bytearray(sim.memory), regs[25] - t0, p, list(regs)

    def event(self, ram, R, line=100):
        """-> problems"""
        c, m, nm = self.c, self.m, self.m.nm
        first = ram[S('local.first_pass') - RAM]
        c['first passes' if first else 'passes'] += 1
        full, t, p, end = self.original(ram, R)
        bare = self.original(ram, R, True)[0]
        m.start, nm.events = float(line * 224), []
        fl = m.run(ram, R, DRAWN)
        late = nm.now() - m.start - t
        c['T'] += int(late)
        c['T least'], c['T most'] = min(c['T least'], int(late)), max(c['T most'], int(late))
        got = bytes(m.mem)
        want = bare
        # all memory but the buffer, the plotters' kept SP and the patched bytes
        a, b = bytearray(full), bytearray(got)
        for q, old, new in self.patch.sites:
            a[q:q + len(new)] = new
        for lo, hi in ((0, RAM), (BUF - 40, BUF_END + 40), (S('local.stack_kept'), S('local.stack_kept') + 2),
                       (S('local.ladder.buffer'), S('local.ladder.buffer') + 40), (R[12] - 40, R[12])):
            a[lo:hi] = b[lo:hi]
        if a != b:
            bad = [q for q in range(65536) if a[q] != b[q]]
            fl.append('memory: %d bytes, first %04X, original %02X, build %02X' % (len(bad), bad[0], a[bad[0]], b[bad[0]]))
        for i in CMP:
            if end[i] != m.sim.registers[i]:
                fl.append('register %d differs: %d' % (i, end[i] - m.sim.registers[i] & 0x7F))
        if shown(got[BUF:BUF_END]) != shown(want[BUF:BUF_END]):
            fl.append('the buffer is not the bare floor')
        c['figures'] += len(p.figs)
        floor = shown(bare[BUF:BUF_END])
        c['figure pixels, original'] += sum(bin(q ^ r).count('1') for q, r in zip(shown(full[BUF:BUF_END]), floor))
        c['figure pixels, build'] += sum(bin(q ^ r).count('1') for q, r in zip(shown(got[BUF:BUF_END]), floor))
        c['most figures'] = max(c['most figures'], len(p.figs))
        off = sum(bin(q ^ r).count('1') for q, r in zip(shown(p.composed(bare[BUF:BUF_END])), shown(full[BUF:BUF_END])))
        c['odd pixels of the game\'s own shifted graphics'] += min(off, ODD)
        if off > ODD:
            fl.append('the original\'s picture is not its floor and these figures')
        if nm.nr[7] & 3:
            fl.append('speed not given back')
            nm.set_speed(0)
        if nm.c['upload into a shown pattern!'] > c['uploads seen']:
            c['uploads seen'] = nm.c['upload into a shown pattern!']
            fl.append('patterns sent into a sprite on show')
        # the commit, with the beam above the picture
        m.start = float(258 * 224)
        R2 = list(end)
        R2[24] = COMMIT
        gain = (R2[15] & 0x80) | (R2[15] + 1 & 0x7F)            # LD DE,nn
        nm.events = []
        fl += m.run(bytes(full[RAM:]), R2, S('local.copy.on'))
        c['T commit'] = max(c['T commit'], int(nm.now() - m.start))
        low = S('local.lower_buffer')
        if (m.sim.registers[4], m.sim.registers[5]) != (low >> 8, low & 255):
            fl.append('DE is not the lower buffer behind the commit')
        fl += ['register %d differs behind the commit' % i for i in (0, 1, 2, 3, 6, 7) if m.sim.registers[i] != R2[i]]
        if m.sim.registers[15] != gain:
            fl.append('R differs behind the commit: %d' % (gain - m.sim.registers[15] & 0x7F))
        self.closed = set(WINDOW) if first else None
        have = m.curtain()
        if have != self.closed:
            fl.append('the curtain: %s' % (have if isinstance(have, str) else 'not shut in front of a level\'s first picture' if first else 'still there in play'))
        want = self.wanted(p)
        have = m.sprites()
        c['most sprites'] = max(c['most sprites'], len(have))
        c['sprites compared'] += len(want)
        if have != want:
            k = next((k for k in range(min(len(have), len(want))) if have[k] != want[k]), min(len(have), len(want)))
            fl.append('sprites: %d shown, %d wanted, first different %d: %s / %s' % (len(have), len(want), k, have[k][:4] if k < len(have) else None, want[k][:4] if k < len(want) else None))
        if m.own[V_LOST]:
            fl.append('%d sprites or patterns found no room' % m.own[V_LOST])
            m.own[V_LOST] = 0
        return fl


def open_event(pair, ram, R, whole=True):
    """A cell of the window gets its colour: the curtain opens there and nowhere else; the game goes on as the original.
    whole: the curtain looked at (else only the cell counted)."""
    m, fl = pair.m, []
    m.start = 0.0
    fl = m.run(ram, R, S('local.open.on'))
    at = R[6] << 8 | R[7]
    want = list(R)
    want[7] = R[7] + 1 & 255
    want[1] = None                                          # F: only Z is read (JR NZ behind it)
    want[15] = (R[15] & 0x80) | (R[15] + 4 & 0x7F)
    fl += ['register %d differs behind an opened cell: %d' % (i, want[i] - m.sim.registers[i] & 0x7F) for i in list(range(13)) + [14, 15] + list(range(16, 24)) if want[i] is not None and m.sim.registers[i] != want[i]]
    if bool(m.sim.registers[1] & 0x40) == bool(R[2] & 1):
        fl.append('Z differs behind an opened cell')
    got = bytearray(ram)
    got[at - RAM] = R[0]
    for q, old, new in pair.patch.sites:
        got[q - RAM:q - RAM + len(new)] = new
    now = bytearray(m.mem[RAM:])
    now[R[12] - 40 - RAM:R[12] - RAM] = got[R[12] - 40 - RAM:R[12] - RAM]
    if now != got:
        fl.append('memory differs behind an opened cell')
    if m.nm.nr[7] & 3:
        fl.append('speed not given back')
        m.nm.set_speed(0)
    if pair.closed is not None:
        pair.closed.discard((at - hwaddr.ATTR >> 5, at & 31))
        pair.closed = pair.closed or None
        if whole or not pair.closed:
            have = m.curtain()
            if have != pair.closed:
                fl.append('the curtain: %s' % (have if isinstance(have, str) else 'not the cells the original has left black'))
    pair.c['T most, a cell opened'] = max(pair.c['T most, a cell opened'], int(m.nm.now()))
    return fl


def _until(sim, stops):
    """The fast simulator on until PC is one of stops."""
    regs = sim.registers
    while regs[24] not in stops:
        sim.run(regs[24])


def ram_of(sim):
    """The 48K the program sees, of a 48K or a 128K recording."""
    mem = sim.memory
    banks = getattr(mem, 'memory', None)
    return bytes(mem[RAM:65536]) if banks is None else b''.join(bytes(b) for b in banks[1:4])


def hide_event(m, ram, R):
    """The window emptied: no sprite, and the game goes on with the original's registers."""
    m.start = 0.0
    fl = m.run(ram, R, S('local.hide.on'))
    want = {0: 0, 1: R[1], 15: (R[15] & 0x80) | (R[15] + 2 & 0x7F), 6: S('local.window_colours') >> 8, 7: S('local.window_colours') & 255, 12: R[12]}
    fl += ['register %d differs behind the emptier' % i for i, v in want.items() if m.sim.registers[i] != v]
    if m.sprites():
        fl.append('%d sprites left on the empty window' % len(m.sprites()))
    return fl


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (the original); from the head of every pass the original and the patched code draw it from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
    st = {'frame': 0, 'p': None}

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 1000 == 0:
            progress(st['frame'], c)

    def on_pc(pc, sim):
        ram, R = ram_of(sim), list(sim.registers)[:28]
        if st['p'] is None:
            get = lambda a: ram[a - RAM]                # noqa: E731
            if not patch.extra_banks:
                patch.prepare(get)
            st['p'] = Pair(patch, get)
            st['p'].c = c
        c['at ' + T_NAMES[pc]] += 1
        if collect and len(states[pc]) < collect or pc == START and collect and c['passes'] % 400 == 5:
            states[pc].append((R, ram))
        if pc == OPEN:
            fl = open_event(st['p'], ram, R, c['at ' + T_NAMES[pc]] % 18 == 0)      # once a frame
        else:
            fl = hide_event(st['p'].m, ram, R) if pc == HIDE else st['p'].event(ram, R, c['passes'] * 37 % 312)
        for q in fl:
            k = q.split(':')[0][:60] + '!'
            c[k] += 1
            if len(ex[k]) < 5:
                ex[k].append((st['frame'], q[:200]))

    n, err = rzx.trace(rzx_path, {START, HIDE, OPEN}, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        c['replay desynchronised!'] += 1
        ex['replay'].append((err[:80],))
    return c, ex, states


T_NAMES = {S(n): n for n in T.sites}


# ---------------------------------------------------------------------------------------------
# unit cases and negative controls
# ---------------------------------------------------------------------------------------------

def unit_tests(patch, states):
    """What the recording does not reach: every picture at every shift, on the floor and at the ceiling, at both edges; every ball size
    at every height and the burst; both ladders at every shift; 128 sprites and one figure too many; a first pass over sprites; the
    four speeds; the interiors of the patched sites."""
    u = collections.Counter()

    def ok(name, fl):
        u['%s %s' % (name, 'ok' if not fl else 'FAIL!')] += 1
        if fl:
            u.setdefault('why ' + name + ': ' + '; '.join(fl)[:200], 1)
    base = next((s for s in states.get(START, [])), None)
    if base is None:
        return u
    R0, ram0 = base
    peek = lambda a: ram0[a - RAM]              # noqa: E731
    if not patch.extra_banks:
        patch.prepare(peek)

    def one(pair, calls, speed=0):
        """A list of single figures noted by the build, then shown. calls: (site, registers, stack, memory, picture, x, y, mirrored)"""
        m, fl, p = pair.m, [], Pass(peek)
        ram = bytearray(ram0)
        ram[S('local.first_pass') - RAM] = 0
        m.start = 0.0
        m.nm.set_speed(speed)
        R = list(R0)
        fl += m.run(bytes(ram), R, S('local.pass.on'))
        for pc, regs, stack, mem, img, x, y, up in calls:
            q, R = bytearray(ram), list(R0)
            for a, v in mem.items():
                q[a - RAM] = v
            sp, back = 0xFF80, S('local.object.back')           # not-address: a stack of its own
            for k, v in enumerate(list(stack) + [back]):
                q[sp + 2 * k - RAM:sp + 2 * k + 2 - RAM] = v.to_bytes(2, 'little')
            for i, v in regs.items():
                R[i] = v
            R[12], R[24] = sp, pc
            m.nm.set_speed(speed)
            fl += m.run(bytes(q), R, back)
            if m.sim.registers[12] != sp + 2 * len(stack) + 2:
                fl.append('stack')
            if m.sim.registers[15] != gain_of(q, pc, R, stack):
                fl.append('R')
            if m.nm.nr[7] & 3 != speed:
                fl.append('speed %d not given back' % speed)
            p.figs.append((img, x, y, up))
        m.nm.events = []
        R = list(R0)
        R[24] = COMMIT
        fl += m.run(bytes(ram), R, S('local.copy.on'))
        want, have = pair.wanted(p), m.sprites()
        if have != want:
            fl.append('sprites: %d shown, %d wanted' % (len(have), len(want)))
        if m.nm.c['upload into a shown pattern!'] > pair.c['uploads seen']:
            pair.c['uploads seen'] = m.nm.c['upload into a shown pattern!']
            fl.append('patterns sent into a sprite on show')
        if m.own[V_LOST]:
            fl.append('found no room')
            m.own[V_LOST] = 0
        return fl

    def gain_of(q, pc, R, stack):
        """R behind the original's own plotter."""
        from skoolkit import CSimulator
        sim = CSimulator(bytearray(patch.rom) + q, None)
        for i, v in enumerate(R):
            sim.registers[i] = v
        if pc != LADDER and pc != OBJECT:                       # the ball's graphic: the callers load it before
            at, width, rows, groups = ball_at(peek, R[0])
            for i, v in ((3, groups), (4, rows >> 8), (5, rows & 255), (6, at >> 8), (7, at & 255)):
                sim.registers[i] = v
        sim.run(pc, S('local.object.back'))
        return sim.registers[15]

    def thing(n, alt, up, x):
        r = record(peek, n)
        y = r['ceiling' if up else 'floor']
        return (OBJECT, {8: r['at'] >> 8, 9: r['at'] & 255, 2: x & 7}, [BUF - 1 + LINE * y + (x >> 3)],
                {S('local.ceiling'): int(up), S('local.alternate'): 255 * alt}, n + NALT * (alt and n >= 48), x, y + TOP, int(up))

    def ball(a, y):
        at = BUF + 14 + LINE * y
        return BALL, {0: a, 22: at >> 8, 23: at & 255}, [], {}, NREC + NALT + a // 2, 8 * 15, y + TOP, 0

    def ladder(near, x):
        at = BUF - 1 + LINE * (0 if near else 32) + (x >> 3)
        return LADDER, {2: x & 7, 6: at >> 8, 7: at & 255}, [], {S('local.ladder.nearer'): near}, NREC + NALT + NBALL + near, x, TOP + (0 if near else 32), 0
    pair = Pair(patch, peek)
    for n in range(NREC):
        for alt in (0, 1):
            for up in (0, 1):
                fl = []
                for x in (-15, -8, 1, 34, 67, 100, 133, 166, 246, 200):
                    fl += one(pair, [thing(n, alt, up, x)])
                ok('every object, floor and ceiling', fl)
    for a in range(0, 2 * NBALL, 2):
        ok('every ball', [q for y in (0, 1, 40, 88, 104) for q in one(pair, [ball(a, y)])])
    for near in (0, 1):
        ok('ladders', [q for x in range(-15, 248, 9) for q in one(pair, [ladder(near, x)])])
    for speed in range(4):
        pair = Pair(patch, peek)
        ok('the four speeds', one(pair, [thing(3, 0, 0, 77), ball(20, 60), ladder(1, 200), thing(62, 1, 1, 30)], speed))
    pair, k = Pair(patch, peek), 0
    for turn in range(40):                                              # the ring of patterns goes round
        calls = [thing((7 * (turn + i)) % NREC, (turn + i) & 1, i & 1, 10 + 23 * i) for i in range(10)]
        ok('patterns making room', one(pair, calls))
    pair = Pair(patch, peek)
    for turn in range(30):                                              # four pictures stay on show while the ring goes over them
        calls = [thing(n, 0, 0, 20 + 50 * i) for i, n in enumerate((3, 15, 35, 59))]
        ok('patterns on show kept', one(pair, calls + [thing((11 * turn + 5 * i) % NREC, 0, 1, 10 + 25 * i) for i in range(9)]))
    big = [ladder(1, 60 + 30 * i) for i in range(5)] + [thing(3, 0, 0, 8 * i) for i in range(12)]       # 80 + 48 = 128 sprites
    ok('128 sprites', one(Pair(patch, peek), big))
    fl = one(Pair(patch, peek), big + [ball(4, 50)])
    ok('one figure too many is left out', [] if any('found no room' in q for q in fl) and not any('did not come' in q for q in fl) else ['not noticed: %s' % fl])
    for n, (R, ram) in enumerate(states[START][:6]):
        ram = bytearray(ram)
        ram[S('local.first_pass') - RAM] = 0                            # a state may be a level's first pass itself
        ram = bytes(ram)
        pair = Pair(patch, peek)
        fl = pair.event(ram, R)
        q = bytearray(ram)
        q[S('local.first_pass') - RAM] = 1
        fl += pair.event(bytes(q), R)
        for k, (row, col) in enumerate(WINDOW):                             # its cells opened, with both palettes in turn
            O = list(R)
            at = hwaddr.ATTR + 32 * row + col
            O[0], O[2], O[6], O[7], O[24] = 0x47, k & 31, at >> 8, at & 255, OPEN
            fl += open_event(pair, bytes(q), O, k % 60 == 0)
        ok('a level\'s first pass over sprites', fl)
        fl = pair.event(ram, R)
        H = list(R)
        H[24] = HIDE
        ok('the window emptied over sprites', fl + hide_event(pair.m, ram, H))
    ends = {ON[OBJECT], ON[BALL], ON[LADDER], S('local.pass.on'), S('local.copy.on'), S('local.hide.on'), S('local.open.on')}
    ok('no hook goes on inside a patched site', ['%04X' % e for e in ends if any(a < e < a + 3 for a in JP)])
    return u


def _byte(sym, new, off=0, block='page'):
    def f(patch):
        prof = copy.deepcopy(patch.prof)
        h = prof['hooks']
        b = bytearray(bytes.fromhex(h[block]))
        o = int(h['syms'][sym], 16) - (0 if block == 'page' else ROM_ORG) + off
        b[o:o + len(new)] = new
        h[block] = b.hex().upper()
        return Patch(prof=prof, colours=patch.cmap, outline=patch.outline)
    return f


def _thick(patch):
    """A second ring round the outline."""
    q = Patch(prof=patch.prof, colours=patch.cmap)
    base = q.prepare

    def prepare(peek):
        global picture
        real = picture
        try:
            def picture(*a, **k):
                out = real(*a, **k)
                out.update({p: BLACK for p in figoutline.outline(out) if p[1] < 60})
                return out
            base(peek)
        finally:
            picture = real
        return q
    q.prepare = prepare
    return q


def _without(site):
    def f(patch):
        q = Patch(prof=patch.prof, colours=patch.cmap)
        q.sites = [s for s in q.sites if s[0] != site]
        return q
    return f


NEGATIVES = {
    'the list never sent': _byte('p_commit.sent', b'\x18'),
    'sprites of the last pass left on': _byte('p_commit.more', b'\x18'),
    'the ball drawn by the game': _without(BALL),
    'an emptied window keeps its sprites': _without(HIDE),
    'ceiling objects not mirrored': _byte('p_object.up', b'\0', 1),
    'patterns on show overwritten': _byte('h_record.busy', b'\x18\0\x18\0'),
    'an outline two pixels thick': _thick,
    'the curtain never closed': _byte('h_close', b'\xC9'),
    'the curtain left on in play': _byte('p_open.more', b'\x18', -10),
    'the curtain gone at the first cell': _byte('p_open.more', b'\x20\0', -10),
}


def negative_patches(patch):
    return [(n, f(patch)) for n, f in NEGATIVES.items()]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=2)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['sprites compared']:
        fails['no figure reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    why = [k[4:] for k in u if k.startswith('why ')]
    u = {k: v for k, v in u.items() if not k.startswith('why ')}
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        from . import visiblecheck
        visiblecheck.report(runchecks.RUN, 'pixels of figures in the picture the copy takes: the original\'s against the build\'s (its colours are the '
                            'floor\'s bands; no routine writes a cell for a figure)', c['figure pixels, original'], c['figure pixels, build'], c['figure pixels, original'])
        outcome = {}
        for nname, q in negative_patches(patch):
            caught = [k for k in verify(q, r, stop=min(quick or 600, 600))[0] if k.endswith('!')]
            outcome[nname] = bool(caught or [k for k in unit_tests(q, states) if k.endswith('FAIL!')])
        clean = not fails
        runchecks.negatives(runchecks.RUN, outcome if clean else {k: None for k in outcome},
                            why='' if clean else 'the build itself fails its verify: the controls do not count')
        missed = [k for k, v in outcome.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught' % (len(outcome) - len(missed), len(outcome)))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    for w in why[:5]:
        say('            %s' % w)
    n = max(c['passes'], 1)
    say('Verify    : %s  %d frames, %d passes and %d first passes of a level, %d figures (at most %d a pass), %d sprites compared (at most %d at once); every '
        'picture of the original is its floor and these figures; pixels of figures: original %d, build %d -> %s' % (
            os.path.basename(r), c['frames'], c['passes'], c['first passes'], c['figures'], c['most figures'], c['sprites compared'], c['most sprites'],
            c['figure pixels, original'], c['figure pixels, build'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    say('            T the drawing of a pass takes more than the original\'s: mean %d, least %d, most %d; the commit at most %d' % (
        c['T'] // n, c['T least'], c['T most'], c['T commit']))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : impossaball (ball, objects and ladders noted instead of drawn, shown as sprites with the copy)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
