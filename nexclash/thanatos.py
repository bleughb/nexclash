"""Thanatos (Durell 1986, 128K file) engine 'thanatos': dragon, riders, creatures, boats, houses, stones and flames as ready-made,
paintable pictures on two Layer 2 screens over the game's own screen. Facts: games/thanatos.md; hooks: asm/thanatos_hooks.asm;
places: docs/sites/thanatos.json; the pictures' addresses and colours: nexclash/thanatos_pictures.py.

One masked drawer of the game puts scenery and figures into a back buffer. For a picture of the directory (its address and one of
the colours the game gives it) the hook lays the ready-made picture on the hidden Layer 2 screen instead: solid inside, a line of one
dot round it, clipped to the play area. The game's own scenery (drawn in the colours it stands on, and the red castles, whose filler
reads the buffer's colour cells) stays in the buffer. Drawing order = the game's. The two screens change places after the buffer's copy.
For every figure the game's drawer still runs, at 28 MHz, into a buffer page of its own (PG_OWN): R, the registers and the interrupts taken
in it stay the game's own, and that buffer tells which dots the figures' masks take from the dark patches on the ground.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, scenerypaint, sitetable, spritecheck
from .thanatos_pictures import TABLE

GAME = 'thanatos'
T = sitetable.load(GAME)
S = T.site
PAGE = hwaddr.BANK_SIZE // 2
RAM = hwaddr.SCREEN
ALL = 0x10000                                   # not-address: 64K
ORG = 0x2000                                    # not-address: slot 1, where the hooks' page stands
PG_HOOK, PG_OWN, PG_L2, PG_DIR = 24, 25, 32, 42  # not-address: Next pages
D_PTR, D_ENTRIES, D_FIRST, D_HIGHS = 0x10, 0x90, 0x91, 0x3F      # not-address: the directory page (asm D_*)
D_ZERO, D_PAL = 0x1A00, 0x1B00                  # not-address: the directory page
WIDE, LINES = 256, 128                          # not-address: the play area
DRAW, DESC = S('plotter.entry'), S('local.plotter.descriptor')
COMMIT, CALL, CLEAR = S('local.commit'), S('local.copier.call'), S('local.clear')
END = S('local.pass.end')
BUF = S('local.buffer')
TAIL, TAIL_ROOM = S('start.tail'), 256          # not-address: a length
SCENERY = 128                                   # not-address: the colour byte "as the cells are"
TRANS = 0xE3                                    # not-address: RRRGGGBB, the transparent colour
RGB = (0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)          # not-address: RRRGGGBB, the drawer paints every figure BRIGHT
PARTS = ('body', 'inside', 'line')
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
SITES = ((DRAW, 'h_fig', 0xC3), (COMMIT, 'h_pre', 0xC3), (CALL, 'h_commit', 0xCD), (CLEAR, 'h_hide', 0xC3))      # not-address: JP, CALL
WAITS = 1.16                                    # memory waits at 28 MHz, as a share of the hooks' fast T
RSP, RPC, RT, IYH, IYL = 12, 24, 25, 10, 11     # not-address: simulator registers
LIMIT = S('local.plotter.limit')                # the game's lowest line for a picture: higher at sea
ROOM, CELL_CLEAR = S('local.own.room'), S('local.cell.clear')
PATCHES = tuple(S('local.patch.' + k) for k in 'abcd')           # dark patches on the ground: the figures' masks cut them
GROUND = 88                                     # not-address: the first line of the ground
OWN3 = 0x6000                                   # not-address: slot 3, where the drawer works
OWN_SPEED = 1.16 / 8                            # the game's drawer at 28 MHz, waits included, against 3.5 MHz
SPSAVE = S('local.copier.sp')                   # the copier keeps SP there while it copies


PICTURES = [(int(a, 16), tuple(c)) for a, c in TABLE['pictures']]
_STARTS = [(int(a, 16), k) for a, k in TABLE['kinds']]


CUTS = tuple(int(a, 16) for a in TABLE['cut'])      # scenery drawn over figures (the sea's waves): it takes their dots away
CUT = TRANS                                     # not-address: the palette entry of that number is the transparent colour


def kind_of(addr):
    return [k for a, k in _STARTS if a <= addr][-1]


def _kinds():
    out = []
    for a, cols in PICTURES:
        for c in cols:
            if (kind_of(a), c) not in out:
                out.append((kind_of(a), c))
    return sorted(out)


INKS = ('black', 'blue', 'red', 'magenta', 'green', 'cyan', 'yellow', 'white')
KINDS = tuple('%s_%s' % (k, INKS[c]) for k, c in _kinds())
_FREE = [i for i in range(1, 256) if i != TRANS]                 # not-address: palette entries
ENTRY = {(k, p): _FREE[3 * i + j] for i, k in enumerate(KINDS) for j, p in enumerate(PARTS)}
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='every kind has its own palette entries', kinds=KINDS, body=1, inside=2, outline=3,
                          entries={k: tuple(ENTRY[k, p] for p in PARTS) for k in KINDS}),
            'note': 'key KIND:address:line:dot of the picture\'s box (its margin included): a palette entry 0-255, 0 = see-through; the '
                    'entries above the kinds\' own are free (their colour: RRRGGGBB = their number)'}
scenery_map = scenerypaint.ula_map              # the landscape's colours are the screen's cells
CMP = hooklib.CMP_R


def load_profile():
    return enginekit.load_profile(GAME)


class _View:
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(RAM) + bytes(flat)
        self.banks = {b: bytes(flat[i * RAM:i * RAM + RAM]) for i, b in enumerate((5, 2, 0))}


def is_thanatos(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        snap = _View(snap.banks[5] + snap.banks[2] + snap.banks[0])
    return T.accepts(snap)


def load_colours():
    with open(COLOURS) as f:
        return json.load(f)['entries']


def _rom():
    from . import z80tonex as zt
    return zt.rom48()


# ---- the pictures, read with the game's own drawer --------------------------------------------------------------------------

class Pic:
    """One picture as drawn unturned: rows of parts (0 outside, 1 body, 2 inside, 3 line) with a margin of one dot. What the game's
    mask clears further out than one dot is see-through (the mask is wider than the figure in places). x0, y0: its
    corner from the call's place; lines, bytes, mask kind: its head in the game."""


def _run(m, regs, stop):
    from . import sk
    s = sk.rw_simulator()(m, regs)
    R, ops, mem, n = s.registers, s.opcodes, s.memory, 0
    while R[RPC] != stop:
        ops[mem[R[RPC]]]()
        n += 1
        if n > 400000:                                          # not-address: instructions
            raise RuntimeError('the drawer did not return')
    return mem


def _drawn(base, addr, fill):
    """The drawer on a buffer full of `fill`: 128 whole numbers, a line each."""
    m = bytearray(base)
    m[BUF:BUF + 4096] = bytes((fill,)) * 4096                   # not-address: the buffer's length
    m[DESC - 1], m[DESC] = 0, 0x84                              # not-address: unturned; colour cells left alone
    sp, stop = 0x5F00, 0x0100                                   # not-address: a stack and a return place for this one call
    m[sp:sp + 2] = stop.to_bytes(2, 'little')
    m = _run(m, {'PC': DRAW, 'SP': sp, 'HL': addr, 'BC': 70 << 8 | 8, 'A': 0, 'F': 0}, stop)     # not-address: line 70, cell 8
    return [int.from_bytes(bytes(m[BUF + 32 * y:BUF + 32 * y + 32]), 'big') for y in range(LINES)]


def decode(base, addr):
    ink = _drawn(base, addr, 0)
    cut = [~v & (1 << WIDE) - 1 for v in _drawn(base, addr, 255)]
    get = lambda rows, x, y: rows[y] >> (WIDE - 1 - x) & 1
    ys = [y for y in range(LINES) if ink[y] | cut[y]]
    every = 0
    for y in ys:
        every |= ink[y] | cut[y]
    xs = [x for x in range(WIDE) if every >> (WIDE - 1 - x) & 1]
    x0, x1, y0, y1 = xs[0] - 1, xs[-1] + 1, ys[0] - 1, ys[-1] + 1
    w, h = x1 - x0 + 1, y1 - y0 + 1
    I = [[get(ink, x0 + x, y0 + y) for x in range(w)] for y in range(h)]
    C = [[get(cut, x0 + x, y0 + y) for x in range(w)] for y in range(h)]
    near = lambda x, y: [(a, b) for a, b in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)) if 0 <= a < w and 0 <= b < h]
    out, todo = {(0, 0)}, [(0, 0)]                              # what the drawing does not enclose
    while todo:
        for a, b in near(*todo.pop()):
            if not I[b][a] and (a, b) not in out:
                out.add((a, b))
                todo.append((a, b))
    masked = any(map(any, C))
    p = Pic()
    p.rows = []
    for y in range(h):
        row = bytearray(w)
        for x in range(w):
            if I[y][x]:
                row[x] = 1
            elif (x, y) not in out and (C[y][x] or not masked):
                row[x] = 2                                      # enclosed, and the game's mask closes it too
        p.rows.append(row)
    for y in range(h):
        for x in range(w):
            if not p.rows[y][x]:
                by = [(a, b) for a, b in near(x, y) if I[b][a]]
                if by and (C[y][x] or not masked):              # no line where the game's mask leaves a joint open
                    across = {(x - 1, y), (x + 1, y)} <= set(by) or {(x, y - 1), (x, y + 1)} <= set(by)
                    p.rows[y][x] = 2 if across else 3           # between two dots of the body (shading at an open edge): inside
    p.wide = [bytes(C[y][x] and not p.rows[y][x] for x in range(w)) for y in range(h)]       # the game's mask clears it, the build does not
    p.clear = [bytes(I[y][x] or C[y][x] for x in range(w)) for y in range(h)]     # all the game's drawer changes: ink and mask
    p.w, p.h, p.x0, p.y0 = w, h, x0 - 64, y0 - 70               # not-address: from the call's place (cell 8, line 70)
    p.lines, wide = base[addr], base[addr + 1]
    p.turn = (wide & 63) + 15 & 56                              # not-address: whole cells
    p.cost = TABLE['cost']['%d,%d' % (wide >> 6, min(max((p.turn >> 3) - 1, 1), 6 if wide >> 6 == 2 else 5 if wide >> 6 == 0 else 4))]
    return p


_DECODED = {}


def decoded(peek):
    base = bytes(bytearray(RAM) + bytes(peek(a) for a in range(RAM, ALL)))
    lo, hi = PICTURES[0][0], ALL
    key = hashlib.md5(base[lo:hi]).digest()
    if key not in _DECODED:
        _DECODED.clear()
        _DECODED[key] = {a: decode(base, a) for a in [a for a, _c in PICTURES] + list(CUTS)}
    return _DECODED[key]


def dots(pic, kind, addr, outline=True, cmap=None):
    """A picture's palette entries, line by line."""
    e = (0,) + tuple(ENTRY[kind, p] for p in PARTS)
    if not outline:
        e = e[:3] + (0,)
    out = bytearray(e[v] for row in pic.rows for v in row)
    for k, v in (cmap or {}).items():
        kk, a, y, x = k.split(':')
        if kk == kind and int(a, 16) == addr:
            if not (0 <= int(y) < pic.h and 0 <= int(x) < pic.w and 0 <= v < 256):
                raise ValueError('colour map: %s: no dot of this picture, or no palette entry' % k)
            out[int(y) * pic.w + int(x)] = v
    return bytes(out)


def palette():
    """Every kind: the game's own ink (BRIGHT), black inside, a black line."""
    pal = bytearray(range(256))
    for (_k, c), k in zip(_kinds(), KINDS):
        pal[ENTRY[k, 'body']], pal[ENTRY[k, 'inside']], pal[ENTRY[k, 'line']] = RGB[c], 0, 0
    pal[0] = TRANS
    return bytes(pal)


def signed(v):
    return v - 256 if v & 128 else v


ROTATE, WIDTHS = S('local.drawer.rotate'), S('local.drawer.widths')
CALL_T, LINE_T, DOT_T = 683, 28, 6.1            # 3.5 MHz T of the hooks (measured): a call, a line (drawn and emptied), a dot


class Patch:
    name = 'Thanatos figures -> ready-made pictures on two Layer 2 screens (hooks in a slot-1 copy of the ROM)'
    uses_printer_buffer = False
    keep_printer_buffer = True                  # the game reads 0x5B00-0x5BFF before it writes it
    hook_page_data = b''
    tail_addr, max_tail = TAIL, TAIL_ROOM
    altrom = (ORG, ORG)                         # Sinclair's ROM in slot 0; slot 1 is the RAM page
    ram_slot1_after_alt = True

    def __init__(self, outline=True, cmap=None, poke=None, spoil=None, own_poke=None):
        """poke {label or (label, offset): bytes}: a broken build; spoil(pages, directory): the same for the pictures."""
        h = load_profile()['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        code = bytearray.fromhex(h['code'])
        for k, v in (poke or {}).items():
            at = (y[k] if isinstance(k, str) else y[k[0]] + k[1]) - y['h_fig']
            code[at:at + len(v)] = v
        self.code, self.outline, self.spoil = bytes(code), outline, spoil
        own = bytearray.fromhex(h['own'])
        for k, v in (own_poke or {}).items():
            own[k:k + len(v)] = v
        self.own_code = bytes(own)
        self.cmap = load_colours() if cmap is None else cmap
        self.stub_extra, self.setup_call = bytes.fromhex(h['setup']), y['setup']
        self.slot1 = (PG_HOOK, y['regs'])
        self.sites = [(a, None, bytes((op,)) + y[s].to_bytes(2, 'little')) for a, s, op in SITES]
        self.extra_banks = {}

    def make(self, peek):
        rom, n = _rom(), self.syms['h_fig'] - ORG
        irq = b'\0\xC3' + self.syms['h_irq'].to_bytes(2, 'little')     # an interrupt in hook mode: the vector's JR reads 0 and comes here
        own = bytearray(peek(a) for a in range(OWN3, OWN3 + PAGE))
        own[:DESC - 1 - OWN3] = bytes(DESC - 1 - OWN3)
        for lo, hi in ((ROTATE, ROTATE + 512), (WIDTHS, WIDTHS + 48)):  # not-address: the drawer's tables
            own[lo - OWN3:hi - OWN3] = bytes(peek(a) for a in range(lo, hi))
        at = CELL_CLEAR - OWN3
        cells = bytes(own[at:at + 32])          # not-address: the routine's length
        if cells.count(b'\x77') != 8 or cells[-1] != 0xC9:              # not-address: LD (HL),A; RET
            raise ValueError('the drawer\'s blanking of colour cells is not as expected')
        own[at:at + 32] = cells.replace(b'\x77', b'\0')               # as many M1 cycles, no dot taken away
        own[ROOM - OWN3:ROOM - OWN3 + len(self.own_code)] = self.own_code
        self.own = bytes(own)
        page = bytearray(rom[ORG:ORG + PAGE])
        page[n:n + len(self.code)] = self.code
        self.page = bytes(page)
        self.pics = decoded(peek)
        flat = bytes(RAM) + bytes(peek(a) for a in range(RAM, ALL))
        self.ground = {a: decode(flat, a) for a in PATCHES}
        pages, self.entries = [bytearray(irq)], collections.defaultdict(list)
        for a, cols in PICTURES + [(a, (SCENERY,)) for a in CUTS]:
            p = self.pics[a]
            row, shift, rest = p.cost
            row = TABLE['lines'].get('%04X' % a, row)
            row, shift = (v * (p.lines - 1) / p.h for v in (row, shift))         # the box here is higher than the game's by its margin
            row, shift, rest = (v * (1 - OWN_SPEED) for v in (row, shift, rest))
            row -= LINE_T + DOT_T * p.w
            for c in cols:
                if c == SCENERY:                # a cutter: no time the drawer would have taken, the hook's own comes off the account
                    data, row, shift = bytes(CUT if v else 0 for line in p.clear for v in line), 0, 0
                    rest = -p.h * (LINE_T + DOT_T * p.w)
                else:
                    data = dots(p, '%s_%s' % (kind_of(a), INKS[c]), a, self.outline, self.cmap)
                if len(pages[-1]) + len(data) > PAGE:
                    pages.append(bytearray(irq))
                at = len(pages[-1])
                pages[-1] += data
                per = max(0, round(row / 2))
                self.entries[a >> 8].append(bytes((a & 255, c, PG_DIR + len(pages))) + at.to_bytes(2, 'little') + bytes((
                    p.w, p.h, p.x0 & 255, p.turn - 9 - (p.x0 + p.w - 1) & 255, p.y0 & 255, -(p.y0 + p.h - 1) & 255))
                    + per.to_bytes(2, 'little') + bytes((round(shift / 2),)) + (round((rest - CALL_T) / 2) & 0xFFFF).to_bytes(2, 'little'))      # not-address: 16 bits
        d = bytearray(PAGE)
        d[:4] = irq                             # not-address: a length
        at = D_ENTRIES
        d[at:at + 2] = none = b'\0\xfe'
        for i in range(D_HIGHS):
            e = self.entries.get(D_FIRST + i)
            d[D_PTR + 2 * i:D_PTR + 2 * i + 2] = (at if e else D_ENTRIES).to_bytes(2, 'little')
            if e:
                if at == D_ENTRIES:
                    at += 2
                    d[D_PTR + 2 * i:D_PTR + 2 * i + 2] = at.to_bytes(2, 'little')
                b = b''.join(e) + none
                d[at:at + len(b)] = b
                at += len(b)
        if at > D_ZERO:
            raise ValueError('the directory does not fit')
        d[D_PAL:D_PAL + 256] = palette()
        if self.spoil:
            self.spoil(pages, d)
        self.dir, self.art = bytes(d), [bytes(x.ljust(PAGE, b'\0')) for x in pages]
        return self

    def banks(self):
        """The directory's and the pictures' 16K banks."""
        a = self.dir + b''.join(self.art)
        a += bytes(-len(a) % (2 * PAGE))
        return {PG_DIR // 2 + k // (2 * PAGE): a[k:k + 2 * PAGE] for k in range(0, len(a), 2 * PAGE)}

    def apply(self, snap):
        if snap.is128 and snap.port7ffd & 7:
            raise ValueError('Thanatos entry must have bank 0 paged at C000')
        ram = bytearray(bytes(RAM) + snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_View(ram[RAM:]))
        if bad:
            raise ValueError('not the Thanatos dump: place %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.make(bytes(ram).__getitem__)
        self.sites = [(a, bytes(ram[a:a + 3]), new) for a, _o, new in self.sites]
        for a, _old, new in self.sites:
            ram[a:a + 3] = new
        n = hwaddr.BANK_SIZE
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * n:k * n + n]) for k in (1, 2, 3))
        self.extra_banks = {PG_HOOK // 2: self.page + self.own}
        self.extra_banks.update(self.banks())


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(str(z80)))
    return patch


# ---- the machine ------------------------------------------------------------------------------------------------------------

class Next(hooklib.NextModel):
    """NextRegs, the slot-0 pages, and Layer 2 behind its write-only map; block copies into the map are done here."""

    def __init__(self, sim, patch, **k):
        rom = _rom()
        self.pages = {PG_DIR: bytearray(patch.dir), 0xFF: rom[:PAGE]}            # not-address: 0xFF: the ROM
        self.pages.update({PG_DIR + 1 + i: p for i, p in enumerate(patch.art)})
        self.l2 = {16: bytearray(WIDE * LINES), 18: bytearray(WIDE * LINES)}     # not-address: Layer 2 banks
        self.slot, self.port, self.drawn, self.flips = 0xFF, 0, 0, []            # not-address: the ROM
        self.up = {3: 11, 5: 5}                                                 # not-address: slots 3 and 5 and the pages in them
        self.ram = {PG_OWN: patch.own}                                          # pages out of sight
        hooklib.NextModel.__init__(self, sim, t_line=228, lines=311, **k)
        self.nr.update({0x12: 16, 0x13: 18})                                     # not-address: registers and banks

    def nextreg(self, reg, v):
        if reg == hwaddr.NR_MMU0:
            m = self.sim.memory
            if v not in self.pages:
                self.c['an unknown page!'] += 1
                return
            if self.slot == PG_DIR:
                self.pages[PG_DIR] = m[:PAGE]
            m[:PAGE] = self.pages[v]
            self.slot = v
        elif reg - hwaddr.NR_MMU0 in self.up:
            m, k = self.sim.memory, reg - hwaddr.NR_MMU0
            if v != self.up[k]:
                if v not in self.ram:
                    self.c['an unknown page!'] += 1
                    return
                at = k * PAGE
                self.ram[self.up[k]] = bytes(m[at:at + PAGE])
                m[at:at + PAGE] = self.ram.pop(v)
                self.up[k] = v
        elif reg == 0x12:                                       # not-address: NextReg number
            self.flips.append(self.line())
        hooklib.NextModel.nextreg(self, reg, v)

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_LAYER2:
            self.port = value
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def block(self, op):
        """LDIR, LDIRX, LDDRX with the write map on: -> done."""
        m, R = self.sim.memory, self.sim.registers
        hl, de, n = R[6] << 8 | R[7], R[4] << 8 | R[5], R[2] << 8 | R[3]
        l2, seg = self.l2.get(self.nr[0x13]), (self.port >> 6) * 0x4000         # not-address: the hidden screen, a 16K part
        if not self.port & 8 or n > 256 or de + n > 0x4000 or seg + de + n > WIDE * LINES or self.nr[0x12] == self.nr[0x13]:     # not-address: a machine constant
            self.c['a write outside the hidden screen!'] += 1
            return
        step = -1 if op == 0xBC else 1                                          # not-address: LDDRX
        for i in range(n):
            v = m[hl + i * step]
            if v or op == 0xB0:                                                 # not-address: LDIR
                l2[seg + de + i] = v
        hl, de = hl + n * step, de + n
        R[6], R[7], R[4], R[5], R[2], R[3] = hl >> 8 & 255, hl & 255, de >> 8, de & 255, 0, 0
        R[RPC] += 2
        R[RT] += 21 * n - 5


SPARE_STACK = 96                                # not-address: bytes under SP a pass may leave different: the hooks and the interrupts inside them
QUICK = 3000000                                 # not-address: instructions of a pass
DRAWER = (DESC - 1, DESC + 32)                  # not-address: the drawer's own work bytes
BODY_ = (DRAW - 2, 0x8000)                      # not-address: the drawer's operands in slot 3: a figure's stand in the own page


def run_pass(mem, regs, patch=None, nx=None, rfeed=None, skip=()):
    """From the end of a copy to the end of the next. -> (sim, calls, R at the drawer's returns, T, NextModel, stopped why).
    skip: figures the drawer leaves out at once (with rfeed: R at its returns): the landscape alone."""
    sim = _sim(mem, regs)
    R, ops, m = sim.registers, sim.opcodes, sim.memory
    calls, rs, back, t0, at, took = [], [], [], R[RT], [], []
    owed = lambda nx, m: 0 if nx is None else int.from_bytes(m[patch.syms['v_owe']:patch.syms['v_owe'] + 3], 'little', signed=True)
    run_pass.paid = []
    run_pass.took = took                                        # T a call of the drawer, what the build owes for it included
    if patch:
        m[:PAGE] = _rom()[:PAGE]
        for a, _old, new in patch.sites:
            m[a:a + 3] = new
        new = Next(sim, patch)
        if nx is None:
            m[ORG:ORG + PAGE] = patch.page
        else:
            m[ORG:ORG + PAGE] = nx.slot1
            new.pages[PG_DIR], new.l2, new.port, new.ram = nx.pages[PG_DIR], nx.l2, nx.port, nx.ram
            new.nr.update(nx.nr)
        nx = new
        t0 = nx.now()
    first, n, fast = True, 0, 0
    while True:
        pc = R[RPC]
        if pc == END and not first:
            break
        first = False
        if pc == DRAW:
            sp = R[RSP]
            back.append((m[sp] | m[sp + 1] << 8, sp + 2))
            calls.append((R[6] << 8 | R[7], R[2], R[3], R[0], m[DESC - 1] & 0xE0, m[DESC], m[LIMIT]))      # not-address: the drawer drops the low bits
            at.append((nx.now() + fast * (WAITS - 1) / 8 if patch else R[RT], owed(nx, m)))
            if skip and calls[-1][:1] + calls[-1][5:6] in skip:
                R[RPC], R[RSP] = back[-1]
                continue
        elif back and pc == back[-1][0] and R[RSP] == back[-1][1]:
            back.pop()
            took.append((nx.now() + fast * (WAITS - 1) / 8 if patch else R[RT]) - at[-1][0] + 2 * (owed(nx, m) - at[-1][1]))
            run_pass.paid.append(2 * (owed(nx, m) - at[-1][1]))
            if rfeed is None:
                rs.append(R[15])
            else:
                if len(rs) < len(rfeed):
                    R[15] = rfeed[len(rs)]
                rs.append(0)
        if m[pc] == 0x76:                                       # not-address: HALT: the game waits for a person
            return sim, calls, rs, 0, nx, 'the game waits'
        if patch and nx.nr[7] & 3 == 3 and pc >= RAM:           # not-address: 28 MHz: the game's drawer for a figure, a routine of the hooks
            t = R[RT]
            if m[pc] == 0xED and m[pc + 1] == 0xB0:             # not-address: LDIR
                _ldir(m, R)
            else:
                ops[m[pc]]()
            fast += R[RT] - t
        elif patch and pc < RAM:
            if R[RT] < 0:
                raise ValueError('clock')
            if m[pc] == 0xED and nx.port & 1 and m[pc + 1] in (0xB0, 0xB4, 0xBC):       # not-address: block copies
                t = R[RT]
                nx.block(m[pc + 1])
                fast += R[RT] - t
            else:
                t = R[RT]
                ops[m[pc]]()
                fast += (R[RT] - t) * (nx.nr[7] & 3 == 3)
        else:
            ops[m[pc]]()
        n += 1
        if n > QUICK:
            return sim, calls, rs, 0, nx, 'no end'
    t = R[RT] - t0
    if patch:
        t = nx.now() - t0 + fast * (WAITS - 1) / 8
        nx.slot1 = bytes(m[ORG:ORG + PAGE])
    return sim, calls, rs, t, nx, None


def _ldir(m, R):
    hl, de, n = R[6] << 8 | R[7], R[4] << 8 | R[5], R[2] << 8 | R[3]
    m[de:de + n] = m[hl:hl + n]
    hl, de = hl + n, de + n
    R[6], R[7], R[4], R[5], R[2], R[3] = hl >> 8, hl & 255, de >> 8, de & 255, 0, 0
    R[RPC] += 2
    R[RT] += 21 * n - 5


def _sim(mem, regs):
    from . import sk
    sim = sk.rw_simulator()(bytearray(mem))
    for i in range(min(len(sim.registers), 29)):
        sim.registers[i] = regs[i]
    sim.registers[RT] = 0
    return sim


def is_scenery(mem, addr, colour):
    """What stays in the game's buffer: scenery without a colour, the castles (red, blue, black), moon and sun, empty pictures."""
    return colour in (SCENERY, 0, 1, 2) or not mem[addr] or addr in (S('local.scenery.moon'), S('local.scenery.sun'), S('local.scenery.none'))


class Truth:
    """What the hidden screen must hold: painted here from the game's own calls, with no use of the hooks."""

    def __init__(self, patch):
        self.ground, self.pics, self.has = patch.ground, patch.pics, {(a, c) for a, cols in PICTURES for c in cols}
        self.data = {}
        self.patch, self.missed = patch, []        # missed: (address, colour, line, cell, dots, flags, limit)

    def who(self, mem, calls, at):
        """The calls whose picture has a dot at `at`, for a report: ['address colour at line, cell+dots, flags, limit']."""
        cut = self.cut
        out = ['%04X %d at %d,%d+%d f%02X l%d' % (q[0], q[5], q[1], signed(q[2]), q[3], q[4], q[6])
               for q in calls if self.paint(mem, [q], collections.Counter())[at]]
        del self.missed[:]
        self.cut = cut
        return out

    def paint(self, mem, calls, c):
        out, self.cut = bytearray(WIDE * LINES), bytearray(WIDE * LINES)           # cut: the game's wider mask took what was there
        self.owner = [0] * (WIDE * LINES)                                          # the figure (1..) on each dot
        n, on = 0, False                        # on: a figure has reached the screen
        for hl, b, cc, a, flags, colour, limit in calls:
            cutter = colour == SCENERY and hl in CUTS
            if cutter and not on:
                continue
            if (hl, colour) not in self.has and not cutter:
                if not is_scenery(mem, hl, colour):
                    c['a figure for a pass without its picture!'] += 1
                    self.missed.append((hl, colour, b, signed(cc), a, flags, limit))
                continue
            p = self.pics[hl]
            if cutter:
                self.data[hl, colour] = bytes(CUT if v else 0 for line in p.clear for v in line)
            else:
                n += 1
                if (hl, colour) not in self.data:
                    self.data[hl, colour] = dots(p, '%s_%s' % (kind_of(hl), INKS[colour]), hl, self.patch.outline, self.patch.cmap)
            d = self.data[hl, colour]
            x = signed(cc) * 8 + a + (p.turn - 9 - (p.x0 + p.w - 1) if flags & 128 else p.x0)
            y = signed(b) - (p.y0 + p.h - 1) if flags & 64 else b + p.y0
            for j in range(max(0, -y), min(p.h, (LINES if flags & 64 else limit) - y)):
                line = p.h - 1 - j if flags & 64 else j
                row, wide = d[line * p.w:][:p.w], p.wide[line]
                if flags & 128:
                    row, wide = row[::-1], wide[::-1]
                at = (y + j) * WIDE
                on = on or max(0, -x) < min(p.w, WIDE - x)
                for i in range(max(0, -x), min(p.w, WIDE - x)):
                    if row[i]:
                        out[at + x + i], self.cut[at + x + i] = row[i], 0
                        self.owner[at + x + i] = 0 if cutter else n
                    elif wide[i] and not flags & 32 and not cutter:            # not-address: the flag "without its mask"
                        self.cut[at + x + i] = 1
        c['pictures drawn'] += n
        c['most pictures in a pass'] = max(c['most pictures in a pass'], n)
        return out


    def holes(self, mem, calls):
        """The dots of dark ground patches that a figure's mask takes away: {place in the play area}. From the game's calls alone."""
        area, last, on = set(), {}, False       # last: who touched a dot last: a figure's mask (True), or an ink or scenery
        gone = set()                            # taken away before scenery drawn after figures: ink over it later is a figure's own
        for hl, b, cc, a, flags, colour, limit in calls:
            fig = (hl, colour) in self.has
            if colour == SCENERY and hl in PATCHES and not flags & 64:                               # not-address: upside down
                top, wide = b + 1 - mem[hl], (mem[hl + 1] & 63) + 15 >> 3
                area |= {y * WIDE + x for y in range(max(GROUND, top), min(b + 1, LINES)) for x in range(max(0, signed(cc)) * 8, min(32, signed(cc) + wide) * 8)}
            if colour == SCENERY and on:
                gone |= {i for i, v in last.items() if v and i in area}
            if not area or not fig and not (on and hl in CUTS + PATCHES and colour == SCENERY):
                on = on or fig
                continue
            on, p = True, self.pics[hl] if hl in self.pics else self.ground[hl]
            x = signed(cc) * 8 + a + (p.turn - 9 - (p.x0 + p.w - 1) if flags & 128 else p.x0)
            y = signed(b) - (p.y0 + p.h - 1) if flags & 64 else b + p.y0
            for j in range(max(0, -y), min(p.h, (LINES if flags & 64 else limit) - y)):
                line = p.h - 1 - j if flags & 64 else j
                ink, clear = p.rows[line], p.clear[line]
                if flags & 128:
                    ink, clear = ink[::-1], clear[::-1]
                at = (y + j) * WIDE
                for i in range(max(0, -x), min(p.w, WIDE - x)):
                    if ink[i] == 1 or clear[i] and not flags & 32:             # not-address: the flag "without its mask"
                        last[at + x + i] = fig and ink[i] != 1
                        if not fig:
                            gone.discard(at + x + i)
        return gone | {i for i, v in last.items() if v and i in area}, area


def screen_bits(mem):
    return [mem[RAM + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) + x] for y in range(LINES) for x in range(32)]      # not-address: the screen's order


def cleared_by(mem, regs, dots):
    """The original's pass once more: for each dot the drawer's call (as run_pass lists them) that last cleared it in the
    back buffer; None: no call did."""
    sim = _sim(mem, regs)
    R, ops, m = sim.registers, sim.opcodes, sim.memory
    at = [(BUF + 32 * (i // WIDE) + i % WIDE // 8, 7 - i % 8) for i in dots]
    was, out, back, call, first, n = [0] * len(dots), [None] * len(dots), None, None, True, 0
    while (R[RPC] != END or first) and n < QUICK:
        first = False
        pc = R[RPC]
        if pc == DRAW:
            sp = R[RSP]
            back = (m[sp] | m[sp + 1] << 8, sp + 2)
            call = (R[6] << 8 | R[7], R[2], R[3], R[0], m[DESC - 1] & 0xE0, m[DESC], m[LIMIT])      # not-address: as in run_pass
        elif back and pc == back[0] and R[RSP] == back[1]:
            back = None
            for k, (a, b) in enumerate(at):
                v = m[a] >> b & 1
                if v != was[k]:
                    out[k], was[k] = None if v else call, v
        ops[m[pc]]()
        n += 1
    return out


class Checker:
    """Pass by pass: the original and the build from one state; the build's Layer 2 side lives on from pass to pass."""

    def __init__(self, patch):
        self.patch, self.nx, self.truth = patch, None, Truth(patch)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.bodies = frozenset(ENTRY[k, 'body'] for k in KINDS)
        self.ink_of = {ENTRY[k, 'body']: q for (_n, q), k in zip(_kinds(), KINDS)}
        self.lines_ = frozenset(ENTRY[k, 'line'] for k in KINDS)
        self.last, self.times = None, []
        self.seen = spritecheck.Passes()

    cases = 5                                   # first cases of each kind kept for the report: frame first

    def note(self, k, frame, *info):
        if len(self.ex[k]) < self.cases:
            self.ex[k].append((frame,) + info)

    def bad(self, k, frame, *info):
        self.c[k + '!'] += 1
        self.note(k, frame, *info)

    def step(self, mem, regs, frame=0, look=False):
        c = self.c
        so, calls, rs, to, _n, why = run_pass(mem, regs)
        if why:
            c['passes left out: ' + why] += 1
            return
        try:
            sp, calls2, rs2, tp, nx, why = run_pass(mem, regs, self.patch, self.nx)
        except (ValueError, RuntimeError, IndexError) as e:
            return self.bad('the build raised', frame, str(e)[:100])
        self.nx = nx
        if why:
            return self.bad('the build does not reach the end of the pass', frame, why)
        c['passes'] += 1
        a, b = so.memory, sp.memory
        if calls != calls2:
            self.bad('other calls of the drawer', frame, len(calls), len(calls2))
        if rs != rs2 or so.registers[15] != sp.registers[15]:   # not-address: R
            k = next((i for i, (x, y) in enumerate(zip(rs, rs2)) if x != y), -1)
            self.bad('R differs', frame, 'after call %d' % k, hooklib.r_check(so.registers[15], sp.registers[15]))
        c['R compared'] += len(rs) + 1
        diff = [i for i in CMP if so.registers[i] != sp.registers[i]]
        if diff:
            self.bad('registers differ', frame, diff)
        own = {x for s, _o, _n2 in self.patch.sites for x in range(s, s + 3)}
        low = so.registers[RSP]
        md = []
        for at in range(0x5800, ALL, 256):                      # not-address: from the colour cells up
            if a[at:at + 256] != b[at:at + 256]:
                md += [x for x in range(at, at + 256) if a[x] != b[x] and x not in own and x not in (SPSAVE, SPSAVE + 1) and not DRAWER[0] <= x < DRAWER[1]
                       and not BODY_[0] <= x < BODY_[1] and not low - SPARE_STACK <= x < low and x >= 0x5A00]       # not-address: below the play area's cells
        if md:
            self.bad('memory differs', frame, len(md), ['%04X' % x for x in md[:6]])
        if nx.slot != 0xFF or nx.port & 1 or nx.nr[7] & 3 or nx.up != {3: 11, 5: 5}:       # not-address: the ROM, the game's pages
            self.bad('a page, the map or the speed left behind', frame, nx.slot, nx.port, nx.nr[7])
        for k, v in nx.c.items():
            if k.endswith('!'):
                self.bad(k[:-1], frame, v)
        if b[self.patch.syms['v_bad']]:
            self.bad('a figure for a pass without its picture', frame, 'more than the list holds')
        del self.truth.missed[:]
        want, got = self.truth.paint(mem, calls, c), nx.l2[nx.nr[0x12]]
        for q in self.truth.missed:
            self.note('a figure for a pass without its picture', frame, '%04X colour %d at line %d cell %d+%d flags %02X limit %d' % q)
        self.figures_seen(frame, want, got if nx.port & 2 else None)
        if want != got:
            w = [i for i in range(len(want)) if want[i] != got[i]]
            self.bad('the shown picture differs', frame, len(w), divmod(w[0], WIDE), want[w[0]], got[w[0]])
        if any(nx.l2[nx.nr[0x13]]):
            self.bad('old copies left on the hidden screen', frame)
        if not nx.port & 2:
            self.bad('the figures are not shown', frame)
        for ln in nx.flips:
            c['changes with the beam in the play area'] += ln < LINES
        c['T original'] += to
        c['T build'] += tp
        self.times.append((frame, to, tp, len(calls), sum(1 for x in calls if (x[0], x[5]) in self.truth.has)))
        s = screen_bits(a)
        self.landscape(mem, regs, calls, rs, b, frame)
        cells = {}
        ground = {(y, x) for q in calls if q[5] > 2 and q[5] != SCENERY and is_scenery(mem, q[0], q[5])     # moon and sun
                  for y in range((q[1] - mem[q[0]]) // 8, q[1] // 8 + 1) for x in range(signed(q[2]), signed(q[2]) + 4)}
        hid = [i for i, v in enumerate(want) if v in self.bodies and not s[i >> 3] >> (7 - (i & 7)) & 1 and not self.truth.cut[i]]
        # the original's own answer: a later figure drawn in colour clears the whole colour cells it stands in (no colour clash),
        # which the decoded mask (colour cells left alone) does not show
        for i, q in zip(hid, cleared_by(mem, regs, hid) if hid else ()):
            if q is not None and (q[0], q[5]) in self.truth.has:
                self.truth.cut[i] = 1
        for i, v in enumerate(want):
            if v:
                c['dots compared'] += 1
                if v in self.bodies:
                    c['body dots'] += 1
                    if not s[i >> 3] >> (7 - (i & 7)) & 1:
                        c['body dots only the game\'s wider mask takes away' if self.truth.cut[i] else 'body dots the original does not show'] += 1
                        if not self.truth.cut[i] and len(self.ex['dots the original hides']) < self.cases:
                            if not self.ex['dots the original hides'] or self.ex['dots the original hides'][-1][0] != frame:
                                self.note('dots the original hides', frame, 'line %d dot %d' % divmod(i, WIDE), self.truth.who(mem, calls, i))
                    cells[i >> 11, i >> 3 & 31] = self.ink_of[v]
                elif v in self.lines_:
                    c['line dots on the original\'s ink'] += s[i >> 3] >> (7 - (i & 7)) & 1
        for (y, x), ink in cells.items():
            c['visible cells checked'] += 1
            holds = [m[0x5800 + 32 * y + x] & 0x47 == 0x40 | ink for m in (a, b)]                # not-address: the colour cells, BRIGHT and ink
            c['visible cells with a figure, original'] += holds[0]
            c['visible cells with a figure'] += holds[1] and (y, x) not in ground
            if holds[1] and (y, x) not in ground and len(self.ex['visible colour cells']) < self.cases:
                dot = next(i for i in range(y * 8 * WIDE, len(want)) if want[i] in self.bodies and i >> 11 == y and i >> 3 & 31 == x)
                self.note('visible colour cells', frame, 'cell %d,%d ink %d attribute original %02X build %02X' % (y, x, ink, a[0x5800 + 32 * y + x], b[0x5800 + 32 * y + x]),      # not-address: the colour cells
                          self.truth.who(mem, calls, dot))
        self.last = (so.memory, sp.memory, want) if look else None

    def figures_seen(self, frame, want, got):
        """The original's figures with a dot on show (one without a known picture too), and those whose own dots the shown screen holds."""
        on, lost = set(), set()
        for i, q in enumerate(self.truth.owner):
            if q:
                on.add(q)
                if got is None or got[i] != want[i]:
                    lost.add(q)
        self.seen.add(frame, list(on) + ['%04X' % q[0] for q in self.truth.missed], on - lost)

    def landscape(self, mem, regs, calls, rs, b, frame):
        """The build's own screen: the game's landscape without figures, less the dots of dark ground patches under a figure's mask."""
        c = self.c
        gone, area = self.truth.holes(mem, calls)
        if not area and c['passes'] % 8:
            return
        alone, _k, _r, _t, _n, why = run_pass(mem, regs, rfeed=rs, skip=self.truth.has)
        if why:
            return self.bad('the landscape alone does not end', frame, why)
        want, got = screen_bits(alone.memory), screen_bits(b)
        for i in gone:
            if want[i >> 3] >> (7 - (i & 7)) & 1:
                want[i >> 3] &= ~(1 << (7 - (i & 7)))
                c['dots of ground patches under a mask'] += 1
        c['landscapes compared'] += 1
        if want != got:
            w = [i for i in range(len(want)) if want[i] != got[i]]
            self.bad('the landscape differs', frame, len(w), divmod(w[0], 32), '%02X %02X' % (want[w[0]], got[w[0]]))

    def result(self):
        return self.c, dict(self.ex)


def hook_times(checker):
    """The passes' 3.5 MHz T, whole: (the original's, the build's), memory waits included."""
    return checker.c['T original'], checker.c['T build']


def flat(sim):
    m = sim.memory
    return b''.join(bytes(m.memory[i]) for i in range(4)) if hasattr(m, 'memory') else bytes(m)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, seen=None):
    """Replay the original; every pass is run again from its first state, original and build."""
    from . import rzx as RZ
    k = Checker(patch)
    k.seen = k.seen if seen is None else seen
    st, states = {'n': 0}, []

    def on_pc(pc, sim):
        mem, regs = flat(sim), list(sim.registers)
        if collect and k.c['passes'] % 40 == 5 and len(states) < collect:
            states.append((mem, regs))
        k.step(mem, regs, st['n'])
        if progress:
            progress(st['n'], k.c)

    def frame_end(_sim):
        st['n'] += 1
    fc, err = RZ.trace(str(rzx_path), {END}, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        k.c['replay stopped: %s!' % err] += 1
    k.c['frames'] = fc
    c, ex = k.result()
    verify.times = k.times
    return (c, ex, states) if collect else (c, ex)


# ---- unit cases and broken builds ---------------------------------------------------------------------------------------------

UNIT_EX = {}
CASE_STACK, CASE_BACK = 0x5F00, 0x5EF0          # not-address: a stack and a return place for one call of a case
PATCH_FIGURE = 0xA884                           # not-address: a picture: the dragon's body
PLACES = ((40, 10, 0, 0), (40, 10, 3, 128), (60, 255, 7, 0), (60, 254, 2, 128), (60, 30, 5, 0), (60, 31, 1, 128), (3, 12, 4, 0),
          (133, 9, 6, 0), (250, 9, 6, 64), (110, 9, 1, 64), (50, 40, 0, 0), (50, 200, 0, 0), (126, 14, 2, 0), (120, 28, 7, 192),
          (127, 0, 0, 0))      # not-address: line, cell, dots, flags


def walk(mem, regs, stop, patch=None, speed=0, irq=None):
    """One stretch of the game from regs to `stop`, in the original or the build; irq: the game's interrupt comes after that many
    steps (the first place after it with interrupts on). -> (sim, NextModel, steps) or None: no end."""
    m = bytearray(mem)
    m[:PAGE] = _rom()[:PAGE]
    if patch:
        m[ORG:ORG + PAGE] = patch.page
        for s, _o, new in patch.sites:
            m[s:s + 3] = new
    sim = _sim(m, regs)
    nx = Next(sim, patch, speed=speed) if patch else None
    R, ops, mm, n, held = sim.registers, sim.opcodes, sim.memory, 0, False
    hooks = patch and (patch.syms['h_fig'], patch.syms['code_end'])
    while R[RPC] != stop:
        pc = R[RPC]
        if irq is not None and n >= irq and R[26] and not held:                                     # not-address: IFF
            irq, sp = None, R[RSP] - 2
            mm[sp], mm[sp + 1], R[RSP], R[26] = pc & 255, pc >> 8, sp, 0                            # not-address: IFF
            R[15] = R[15] & 128 | R[15] + 1 & 127                                                   # not-address: R: the acknowledge
            v = R[14] << 8 | 255                                                                    # not-address: I and the idle bus
            R[RPC] = mm[v] | mm[v + 1] << 8
            continue
        held = mm[pc] == 0xFB                                   # not-address: EI
        low = bytes(mm[hooks[0]:hooks[1]]) if nx and nx.port & 1 else None
        if pc < RAM and mm[pc] == 0xED and nx and nx.port & 1 and mm[pc + 1] in (0xB0, 0xB4, 0xBC):        # not-address: block copies
            nx.block(mm[pc + 1])
        elif patch and mm[pc] == 0xED and mm[pc + 1] == 0xB0:   # not-address: LDIR
            _ldir(mm, R)
        else:
            ops[mm[pc]]()
        if low is not None and low != mm[hooks[0]:hooks[1]]:    # while Layer 2 is written, writes to the hooks' page land in the picture
            nx.c['a write to the hooks\' page with Layer 2 mapped!'] += 1
        n += 1
        if n > 400000:                                          # not-address: instructions
            return None
    walk.taken = irq is None                                    # an interrupt asked for has come
    return sim, nx, n


def left_behind(nx, speed):
    bad = [k[:-1] for k in nx.c if k.endswith('!')]
    if nx.nr[7] & 3 != speed or nx.port & 1 or nx.slot != 0xFF or nx.up != {3: 11, 5: 5}:          # not-address: the ROM, the game's pages
        bad.append('a page, the map or the speed left behind')
    return bad


def same_registers(o, b, lost=()):
    d = [i for i in CMP if i not in lost and o.registers[i] != b.registers[i]]
    return (['R differs'] if 15 in d else []) + (['registers at the return'] if set(d) - {15} else [])       # not-address: R


def case_regs(n, **k):
    """Every register another value, R with both states of bit 7; I and IM the game's."""
    r = [(37 * n + 11 * i + 5) & 255 for i in range(29)]        # not-address: any values
    r[RSP], r[13], r[14], r[RT], r[26], r[27], r[28] = CASE_STACK, 0, 0xFE, 0, 1, 2, 0             # not-address: simulator registers
    return r


def figure_case(patch, truth, mem, addr, colour, place, limit=LINES, speed=0, irq=None, num=0):
    """One call of the drawer, original and build. -> what is wrong"""
    b, cc, a, flags = place
    m = bytearray(mem)
    m[DESC - 1], m[DESC], m[LIMIT], m[LIMIT + 4] = flags, colour, limit, limit - 1
    m[CASE_STACK:CASE_STACK + 2] = CASE_BACK.to_bytes(2, 'little')
    regs = case_regs(num)
    regs[RPC], regs[0], regs[2], regs[3], regs[6], regs[7] = DRAW, a, b, cc, addr >> 8, addr & 255
    w = walk(m, regs, CASE_BACK, patch, speed, irq)
    o = walk(m, regs, CASE_BACK, irq=None if irq is None or not walk.taken else 0)
    if not o or not w:
        return ['no return']
    sim, nx, figure_case.steps = w
    bad = left_behind(nx, speed) + same_registers(o[0], sim)
    c = collections.Counter()
    if truth.paint(mem, [(addr, b, cc, a, flags, colour, limit)], c) != nx.l2[nx.nr[0x13]]:
        bad.append('the drawn picture differs')
    if any(nx.l2[nx.nr[0x12]]):
        bad.append('the shown screen was drawn on')
    return bad


def commit_case(patch, mem, owed, irq, num, entry=COMMIT, stop=COMMIT + 4):
    """The hooks at the copier (to COMMIT + 4: the first alone, with an interrupt inside) against the game's own code: every register."""
    m, regs = bytearray(mem), case_regs(num)
    regs[RPC] = entry
    p = patch.syms['v_owe']
    q = _Paged(patch, {p + i: v for i, v in enumerate(owed.to_bytes(3, 'little', signed=True))})
    w = walk(m, regs, stop, q, num & 3, irq)
    o = walk(m, regs, stop, irq=None if irq is None or not walk.taken else 0)
    if not o or not w:
        return ['no return']
    return left_behind(w[1], num & 3) + same_registers(o[0], w[0])


class _Paged:
    """A patch with bytes of its hook page set."""

    def __init__(self, patch, at):
        self.__dict__.update(patch.__dict__)
        page = bytearray(patch.page)
        for a, v in at.items():
            page[a - ORG] = v
        self.page = bytes(page)


def patch_case(patch, truth, mem, ground, x, line, again=False):
    """A dark patch on the ground, then a dragon's body over it: the mask's dots go from the patch, the rest of it stays."""
    m = bytearray(mem)
    m[BUF:BUF + 4096] = bytes(4096)                             # not-address: the buffer's length
    m[0x7000:0x7200] = b'\x41' * 352 + b'\x48' * 160           # not-address: colour cells, sky and ground
    calls = [(ground, line, x & 255, 3, 0, SCENERY, LINES), (PATCH_FIGURE, line + 4, max(0, x - 1), 2, 0, 4, LINES)]      # not-address: places
    if again:                                                   # scenery over the figure, and the figure once more a little further
        calls += [(ground, line + 2, x & 255, 6, 0, SCENERY, LINES), (PATCH_FIGURE, line + 7, max(0, x) + 1, 0, 0, 4, LINES)]       # not-address: places
    regs, sims, nx = case_regs(line), [], None
    for p in (None, patch):
        q, r, cur = p, list(regs), bytes(m)
        for hl, b, cc, a, flags, colour, limit in calls:
            f = bytearray(cur)
            f[DESC - 1], f[DESC], f[LIMIT], f[LIMIT + 4] = flags, colour, limit, limit - 1
            f[CASE_STACK:CASE_STACK + 2] = CASE_BACK.to_bytes(2, 'little')
            r[RPC], r[RSP], r[0], r[2], r[3], r[6], r[7] = DRAW, CASE_STACK, a, b, cc, hl >> 8, hl & 255
            w = walk(f, r, CASE_BACK, q)
            if p:
                q = _Paged(q, {})
                q.page, q.own = bytes(w[0].memory[ORG:ORG + PAGE]), w[1].ram[PG_OWN]
            r, cur = list(w[0].registers), bytes(w[0].memory)
        r[RPC], r[RSP] = COMMIT, CASE_STACK
        w = walk(cur, r, COMMIT + 4, q)
        sims.append(bytes(w[0].memory[BUF:BUF + 4096]))         # not-address: the buffer's length
    gone, _area = truth.holes(mem, calls)
    want = bytearray(m)
    for hl, b, cc, a, flags, colour, limit in calls:
        if colour == SCENERY:                                   # the landscape alone
            want[DESC - 1], want[DESC], want[LIMIT] = flags, colour, limit
            want[CASE_STACK:CASE_STACK + 2] = CASE_BACK.to_bytes(2, 'little')
            r = case_regs(line)
            r[RPC], r[0], r[2], r[3], r[6], r[7] = DRAW, a, b, cc, hl >> 8, hl & 255
            want = walk(want, r, CASE_BACK)[0].memory
    want = bytearray(want[BUF:BUF + 4096])                      # not-address: the buffer's length
    n = sum(want[i >> 3] >> (7 - (i & 7)) & 1 for i in gone)
    for i in gone:
        want[i >> 3] &= ~(1 << (7 - (i & 7)))
    patch_case.seen = n, [divmod(i, 32) for i in range(4096) if want[i] != sims[1][i]]       # not-address: the buffer's length
    return [] if bytes(want) == sims[1] and n else ['a ground patch under a figure differs']


def cut_case(patch, truth, mem, figure, colour, wave, flags):
    """A figure, then a wave drawn over it: the wave takes the figure's dots where the game's drawer changes the buffer."""
    calls = [(figure, 90, 10, 2, 0, colour, LINES), (wave, 90, 10, 5, flags, SCENERY, LINES)]      # not-address: line, cell, dots
    m = bytearray(mem)
    m[:PAGE], m[ORG:ORG + PAGE] = _rom()[:PAGE], patch.page
    for s, _o, new in patch.sites:
        m[s:s + 3] = new
    sim = _sim(m, [0] * 29)                                     # not-address: registers
    nx = Next(sim, patch)
    R, ops, mm = sim.registers, sim.opcodes, sim.memory
    for addr, b, cc, a, fl, col, limit in calls:
        mm[DESC - 1], mm[DESC], mm[LIMIT] = fl, col, limit
        mm[CASE_STACK:CASE_STACK + 2] = CASE_BACK.to_bytes(2, 'little')
        R[RPC], R[RSP], R[27], R[26], R[0], R[2], R[3], R[6], R[7] = DRAW, CASE_STACK, 2, 1, a, b, cc, addr >> 8, addr & 255
        n = 0
        while R[RPC] != CASE_BACK:
            pc = R[RPC]
            if pc < RAM and mm[pc] == 0xED and nx.port & 1 and mm[pc + 1] in (0xB0, 0xB4, 0xBC):    # not-address: block copies
                nx.block(mm[pc + 1])
            else:
                ops[mm[pc]]()
            n += 1
            if n > 400000:                                      # not-address: instructions
                return ['no return']
    want = truth.paint(mem, calls, collections.Counter())
    bad = [] if want == nx.l2[nx.nr[0x13]] and CUT in want else ['the sea does not cover the figure']
    return bad + [k[:-1] for k in nx.c if k.endswith('!')]


def clear_case(patch, mem, num=0, irq=None):
    """The game clears the screen: the figures go with it, and the skipped instruction is done, every register as the game's."""
    regs = case_regs(num)
    regs[RPC] = CLEAR
    q = _Paged(patch, {patch.syms['v_shown']: 2})               # not-address: Layer 2 shown
    w = walk(mem, regs, CLEAR + 3, q, num & 3, irq)
    o = walk(mem, regs, CLEAR + 3, irq=None if irq is None or not walk.taken else 0)
    if not o or not w:
        return ['no return']
    return (['figures left on a cleared screen'] if w[1].port & 3 else []) + left_behind(w[1], num & 3) + same_registers(o[0], w[0])


def unit_tests(patch, states, few=False):
    """Every picture in every colour at places that cut it at each edge, turned both ways, at the four speeds; and whole passes."""
    c, truth = collections.Counter(), Truth(patch)
    UNIT_EX.clear()

    def note(bad, *info):
        c['unit cases'] += 1
        for b in bad:
            c[b + '!'] += 1
            UNIT_EX.setdefault(b, info)
    if states:
        mem, n = states[0][0], 0
        for a, cols in PICTURES[::6 if few else 1]:
            for col in cols[:1] if few else cols:
                for i, place in enumerate(PLACES):
                    if (n + i) % 4 and not few and col != cols[0]:
                        continue
                    lim = 124 if i % 3 == 0 else LINES                                             # not-address: a line
                    note(figure_case(patch, truth, mem, a, col, place, lim, (n + i) % 4, None, n + i), '%04X' % a, col, place)
                    if (n + i) % (41 if few else 29) == 0:      # not-address: a share of the cases
                        steps = figure_case.steps               # the same with the game's interrupt, early, inside and late
                        for at in sorted({v % steps for v in (*range(60), *range(60, steps, 1 + steps // 12), *range(steps - 40, steps))}):     # not-address: steps
                            note(figure_case(patch, truth, mem, a, col, place, lim, (n + i) % 4, at, n + i), '%04X' % a, col, place, 'interrupt at', at)
                n += 1
        for i, irq in enumerate([None, *range(0, 70, 1 if not few else 9)]):                        # not-address: steps
            note(clear_case(patch, mem, i, irq), 'the screen clear', irq)
            for owed in (0, -5, 70, 900) if not few else (70,):                                     # not-address: units of 2 T
                note(commit_case(patch, mem, owed, irq, i), 'before the copier', owed, irq)      # not-address: units
        for i in range(2 if few else 8):
            note(commit_case(patch, mem, 100, None, i, COMMIT, END), 'through the copier', i)
        for i, g in enumerate(PATCHES):
            for x in (12, -1, 28, 3 + i):                       # not-address: cells
                for again in (False, True):
                    note(patch_case(patch, truth, mem, g, x, 108 + 3 * i, again), 'a ground patch', '%04X' % g, x, again)              # not-address: lines
        for wave in CUTS:
            for fl in (0, 128):                                 # not-address: the flag "turned round"
                note(cut_case(patch, truth, mem, 0x932C, 5, wave, fl), 'the sea', '%04X' % wave, fl)     # not-address: the city that stands in the sea
        dragon = {a: set(cols) for a, cols in PICTURES if kind_of(a) == 'dragon'}
        note([] if all({4, 5} <= s for s in dragon.values()) else ['a dragon picture without one of its two colours'], 'colours')
        for mem, regs in states[:1] if few else states:
            k = Checker(patch)
            for i in range(2):                                  # twice: the second pass finds what the first left
                k.step(mem, regs)
            r = k.c['T build'] / max(1, k.c['T original'])
            note([x[:-1] for x in k.c if x.endswith('!')] + (["not the original's time"] if not 0.85 < r < 1.18 else []), round(r, 3))
    return c


def _swap(old, new, first=False):
    """{offset: bytes}: `old` in the hooks' code becomes `new`."""
    h = load_profile()['hooks']
    code = bytes.fromhex(h['code'])
    if code.count(old) < 1 or not first and code.count(old) != 1:
        raise ValueError('planted fault: %s stands %d times in the hooks' % (old.hex(), code.count(old)))
    return {('h_fig', code.index(old)): new}


def _own_swap(old, new):
    code = bytes.fromhex(load_profile()['hooks']['own'])
    if code.count(old) != 1:
        raise ValueError('planted fault: %s stands %d times in the own page' % (old.hex(), code.count(old)))
    return {code.index(old): new}


def _hollow(pages, _d):
    gone = {ENTRY[k, 'inside'] for k in KINDS}
    for p in pages:
        for i in range(1, len(p)):
            if p[i] in gone:
                p[i] = 0


def _wide(pages, d):
    """The first picture with the corners of its box black: more than body, inside and outline."""
    e = d[D_ENTRIES + 2:]
    page, at = pages[e[2] - PG_DIR - 1], e[3] | e[4] << 8
    page[at] = page[at + e[5] - 1] = ENTRY[KINDS[0], 'line']


def _missing(_pages, d):
    d[D_ENTRIES + 3] ^= 0x40                    # not-address: the first picture's colour


def negatives():
    y = {k: int(v, 16).to_bytes(2, 'little') for k, v in load_profile()['hooks']['syms'].items()}
    return [('the figures never shown', dict(poke=_swap(b'\x3E\x02\x32' + y['v_shown'], b'\x3E\x00\x32' + y['v_shown']))),
            ('old copies left behind', dict(poke=_swap(b'\xED\xB0\xD1\xC1', b'\x00\x00\xD1\xC1'))),
            ('no picture turned round', dict(poke=_swap(b'\x3E\xBC', b'\x3E\xB4'))),
            ('the time not given back', dict(poke=_swap(b'\x19\x22' + y['v_owe'], b'\x00\x22' + y['v_owe']))),
            ('the sea\'s limit left out', dict(poke=_swap(b'\x3A' + LIMIT.to_bytes(2, 'little'), b'\x3E\x80\x00'))),
            ('the speed not given back', dict(poke=_swap(b'\xED\x92\x07', b'\xED\x92\x0E', True))),
            ('figures left on a cleared screen', dict(poke=_swap(b'\xAF\x32' + y['v_shown'], b'\x00\x00\x00\x00'))),
            ('figures hollow', dict(spoil=_hollow)),
            ('black beyond the outline', dict(spoil=_wide)),
            ('a picture missing', dict(spoil=_missing)),
            ('R one off after a figure', dict(poke=_swap(b'\x3E\xD3\xCD', b'\x3E\xD4\xCD'))),
            ('an interrupt in a hook left out of R', dict(poke=_swap(b'\x86\xC6\xFC\x77', b'\x86\xC6\xFC\x00'))),
            ('ground patches uncut by the figures', dict(own_poke=_own_swap(b'\x1A\xA6\x12', b'\x1A\xB7\x12'))),
            ('the sea does not cover the figures', dict(own_poke=_own_swap(b'\xFE\x9E', b'\xFE\x9C')))]


# ---- builds -------------------------------------------------------------------------------------------------------------------

def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: every register and every RAM byte 0x4000-0xFFFF the
    snapshot's own (patched places included), but for the unused bytes the tail stands in."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(str(z80))
        if patch is not None:
            copy.deepcopy(patch).apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0], after=TAIL)
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26]}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1}
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = bytes(RAM) + bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[0])
        diffs = [a for a in range(RAM, ALL) if mem[a] != ram[a] and not TAIL <= a < TAIL + TAIL_ROOM]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    ok, first, files = True, None, {}
    for suffix, what, p in (('', 'Plain', None), ('_sprites', 'Sprites', Patch()), ('_sprites_nooutline', 'No outline', Patch(outline=False))):
        f = os.path.join(str(out), name + suffix + '.nex')
        if p is None:
            zt.convert(str(z80), f, TAIL, True, quiet=True, keep_printer_buffer=True)
        else:
            zt.convert(str(z80), f, None, True, quiet=True, patch=p)
        bad = boot_check(f, z80, p)
        ok, first, files[suffix] = ok and not bad, first or p, os.path.basename(f)
        with open(f, 'rb') as q:
            md5 = hashlib.md5(q.read()).hexdigest()
        say('%-10s: %s  %s  boot %s' % (what, os.path.basename(f), md5, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': files['_sprites'], 'plain': name + '.nex', 'toggles': dict(figoutline.toggle(files['_sprites_nooutline']))}, f, indent=1)
    return ok, first


# ---- painting -----------------------------------------------------------------------------------------------------------------

def colour_identity(peek):
    b = hashlib.md5()
    for a, p in sorted(decoded(peek).items()):
        b.update(repr((a, p.w, p.h, [bytes(r) for r in p.rows])).encode())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'thanatos-dots-1: kind:address:line:dot', 'inputs': b.hexdigest(), 'geometry': None}


def _built(nex):
    from . import recolour as rc
    have, built = rc.banks(nex), rc.nex_peek(nex)
    if not {5, 2, 0, PG_HOOK // 2, PG_DIR // 2} <= set(have):
        raise ValueError('not a Thanatos sprite build')
    fix = {}
    for name, (a, _s, _op) in zip(('plotter.entry', 'local.commit', 'local.copier.call', 'local.clear'), SITES):
        fix.update({a + i: b for i, b in enumerate(T.expected(name)[:3])})
    return have, lambda a: fix.get(a, built(a))


# the colours a "figures" section names, 1-15: 1 = the figure's own, 2 and 3 black (inside, outline), then white, dark white, dark red, red,
# orange, yellow, green, dark green, cyan, blue, dark magenta, magenta
PAINTS = (None, 0, 0, 0xFF, 0xB6, 0xA0, 0xE0, 0xF0, 0xFC, 0x1C, 0x14, 0x1F, 0x03, 0xA2, 0xE7)                # not-address: RRRGGGBB


def dress_figures(nex, rules):
    """A paint file's "figures" section: every kind's body, inside and outline are palette entries of its own."""
    from . import figpaint, recolour as rc
    bank = bytearray(rc.banks(nex).get(PG_DIR // 2) or b'')
    if not bank or bank[D_PAL] != TRANS:
        raise ValueError('not a Thanatos sprite build')
    if any(':' in k for k in rules):
        raise ValueError('figures: a whole kind takes a colour here; one picture is painted dot by dot ("entries")')
    own = palette()
    for k in KINDS:
        rule = figpaint.rule_for(rules, k)
        for part, place in (('body', 'body'), ('inside', 'inside'), ('outline', 'line')):
            if part in rule:
                n, e = rule[part], ENTRY[k, place]
                bank[D_PAL + e] = TRANS if not n and place == 'line' else 0 if not n else own[ENTRY[k, 'body']] if n == 1 else PAINTS[n - 1]
    return rc.splice(nex, {PG_DIR // 2: bytes(bank)})[0]


def recolour(nex, cmap):
    """Built sprite .nex bytes + colour map -> (new .nex bytes, info). Only the pictures change."""
    from .recolour import splice
    _have, peek = _built(nex)
    out, changed = splice(nex, Patch(cmap=cmap).make(peek).banks())
    return out, {'banks changed': changed, 'map entries used': len(cmap), 'map entries ignored': 0}


# ---- auto ---------------------------------------------------------------------------------------------------------------------
PACE = (0.985, 1.02)                            # the build's time against the original's, over the whole replay
VIS_METHOD = 'the screen\'s colour cells under every figure dot: BRIGHT and the figure\'s own ink'


def auto(a, z80, name, out, say):
    from . import runchecks, visiblecheck
    say('Game      : %s' % name)
    say('Engine    : %s (figures as ready-made pictures on two Layer 2 screens; landscape and castles stay the game\'s)' % GAME)
    ok, _p = build(z80, out, name, say)
    patch = applied(Patch(), z80)
    say('Pictures  : %d in %d kinds, %d pages' % (len(PICTURES), len(KINDS), len(patch.art)))
    seen = spritecheck.Passes()
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=getattr(a, 'quick', None), collect=3, seen=seen)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        pace = c['T build'] / max(1, c['T original'])
        if not c['pictures drawn'] or not PACE[0] <= pace <= PACE[1]:
            fails['no picture checked, or not the original\'s time (%.4f)' % pace] = 1
        if c['body dots the original does not show']:
            fails['dots the original hides'] = c['body dots the original does not show']
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases -> %s' % (u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s %s' % (dict(u), str(UNIT_EX)[:300])))
        say('Verify    : %s  %d frames; passes %d; pictures drawn %d, most in a pass %d; %d dots compared; figures for a pass without their '
            'picture: %d -> %s' % (os.path.basename(str(r)), c['frames'], c['passes'], c['pictures drawn'], c['most pictures in a pass'],
                                   c['dots compared'], c['a figure for a pass without its picture!'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            time of whole passes %.4f of the original\'s; %d screen changes with the beam in the play area; line dots on the '
            'original\'s ink %d; body dots only the game\'s wider mask takes away %d' % (pace, c['changes with the beam in the play area'],
                                                                                  c['line dots on the original\'s ink'], c['body dots only the game\'s wider mask takes away']))
        for k, v in ex.items():
            for q in v:
                say('            %s: frame %s' % (k, str(q)[1:-1][:220]))
        if not i:
            outcomes = {}
            for n, kw in negatives():
                u = unit_tests(applied(Patch(**kw), z80), states, few=True)
                bad = sorted(k for k in u if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-1] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            ok = ok and all(outcomes.values())
            vis = [c[k] for k in ('visible cells checked', 'visible cells with a figure', 'visible cells with a figure, original')]
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
            say('Visible   : cells a figure stands in %d; with the figure\'s colour in the build\'s cells %d; original %d' % tuple(vis))
        ok = ok and not fails
    if a.rzx:
        say('Sprites   : %s' % spritecheck.report(runchecks.RUN, seen))
        ok = ok and runchecks.RUN[-1]['status'] != 'fail'
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok

