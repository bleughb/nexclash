"""How to be a Complete Bastard (Virgin 1987, 128K file) - engine 'complete_bastard': people in colours of their own on Layer 2.
Facts and decisions: games/complete_bastard.md; hooks: asm/complete_bastard_hooks.asm; places: docs/sites/complete_bastard.json
("register": true; no game address stands in this module).

The game makes both halves of its view anew in a buffer every pass (far doorway, people and things from far to near, near doorway)
and copies it to the screen. The build leaves the people out of the buffer and puts them, in the same order, on a hidden Layer 2
picture that is shown right after the copy. A thing or doorway drawn later is taken out of the people behind it. Every person stands
ready coloured in Next pages, one byte a dot, with room for a line round him.

verify() replays the recording on the original. Every pass runs twice from the replay's state: the original's code, and the build's
real code on a model of the Next (slots 0, 1, 6, 7, Layer 2, speeds), from the first half to the cleared buffer, wait and copy
included. The original's screen must be what this module works out from its masks and order; the build's screen must be the same
without the people, and Layer 2 the people without what stands before them. Registers and memory must be the original's, and the
replay goes on with the registers the build leaves. Clearing, big letters and room colours run the same way.
"""
import collections
import hashlib
import json
import os
import random

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, spritecheck, visiblecheck

GAME = 'complete_bastard'
T = sitetable.load(GAME)
S = T.site
PAGE = hwaddr.BANK_SIZE // 2
ORG = 0x2000                                    # not-address: slot 1, where the hooks' page stands
ROM_KEEPS = 0x386E                              # not-address: from here on the page holds ROM bytes (key pad routine, font)
PG_HOOK, PG_L2, PG_ART = 24, 32, 42             # not-address: Next pages
TRANS, BLACK = 0xE3, 0x00                       # not-address: Layer 2 colours RRRGGGBB
TAIL, TAIL_ROOM = S('start.tail'), 128          # not-address: a length
BUF, HALF, ROW = S('local.buffer'), 56, 26      # rows of a half; bytes of a row, 24 of them shown
LEFT, RIGHT, TOP, BOTTOM = 32, 224, 8, 128      # the view on the screen: columns, lines (64-71 between the halves)
KINDS = ('adrian',) + tuple('guest_%02d' % i for i in range(1, 17))              # not-address: by the game's type number
# Adrian is black as the game has him; every guest one fixed colour by type, so that two people with one head, and people who meet, differ
BODY = (BLACK, 0xA0, 0xE0, 0x03, 0x02, 0x03, 0xE0, 0x02, 0xA0, 0x03, 0xE0, 0xA0, 0x02, 0x03, 0xE0, 0xA0, 0x02)      # not-address: RRRGGGBB
NAMES = {0x00: 'black', 0x02: 'blue', 0xE0: 'bright red', 0x03: 'bright blue', 0xA0: 'red'}       # not-address
LIGHT = 0xFF                                    # not-address: the light dots of a guest: bright white
PARTS = ('body', 'inside', 'line')              # the game's ink; the light dots of its mask; the line added round both
# Every kind has three palette entries of its own; they lie on colours one step beside a colour that stays, so that a painter has
# nearly all 256. Entry 0 is transparent, BLACK_AT a black for painting.
_FREE = [i for i in range(256) if i & 0x21 == 0x21]     # not-address: the lowest bits of green and blue
ENTRY = {(k, p): _FREE[3 * i + j] for i, k in enumerate(KINDS) for j, p in enumerate(PARTS)}
BLACK_AT = _FREE[3 * len(KINDS)]
POSES = ((S('local.figures.adrian'), 193), (S('local.figures.men'), 193), (S('local.figures.women'), 145))      # first picture, bytes to the next
HEADS, HEAD = S('local.figures.heads'), 49
HEAD_OF = (0, 0, 1, 2, 1, 2, 3, 3)              # which of a guest's four heads goes with each of his poses (the game's own table)
JP = 0xC3                                       # not-address: an instruction
CALL = 0xCD                                     # not-address: an instruction
HOOKS = (('local.plot.plain.entry', 'h_fig', JP), ('local.plot.mirror.entry', 'h_mir', JP), ('local.door.near', 'h_door', JP),
         ('local.wait.begin', 'h_settle', JP), ('local.copy.call', 'h_copy', JP), ('local.wipe.lower', 'h_wipe', JP), ('local.wipe.upper.call', 'h_wipe2', CALL),
         ('local.letters.begin', 'h_let', JP), ('local.colour.fill', 'h_col', JP), ('local.game.reset', 'h_reset', JP))
PAPERS = tuple(S('local.' + n) for n in ('paper.upper', 'paper.lower'))         # a colour cell of each half
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='every kind has its own palette entries', kinds=KINDS, body=1, inside=2, outline=3,
                          entries={k: tuple(ENTRY[k, p] for p in PARTS) for k in KINDS}),
            'note': 'Key kind:picture:line:byte (kind as in "figures"; picture 0-7, his pose; line 0-31; byte 0-2 from the left): '
                    '[its mask and ink bytes, its 8 colours RRRGGGBB; 0 = the figure\'s own colour, 256 = black]'}
scenery_map = scenerypaint.ula_map              # the rooms' colours are the screen's cells
P = {n: S('local.' + n) for n in ('halves.first', 'pass.done', 'half.begin', 'plot.plain.entry', 'plot.mirror.entry', 'door.draw', 'copy.done',
                                  'wipe.lower', 'wipe.done', 'wipe.upper.call', 'wipe.upper.done', 'letters.begin', 'colour.fill',
                                  'var.kind', 'var.head', 'plot.plain.stack', 'door.table', 'letters.back')}


def load_profile():
    return enginekit.load_profile(GAME)


def is_complete_bastard(snap):
    """The unpatched game's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5])
                               + bytes(snap.banks[2]) + bytes(snap.banks[0]), banks=snap.banks)
    return T.accepts(snap)


# ---- pictures ---------------------------------------------------------------------------------------------------------
def rows_of(kind, pose):
    """The addresses of a person's 32 rows of (mask, ink) x 3."""
    first, step = POSES[(kind > 0) + (kind > 8)]        # not-address: types 1-8 are men
    body = first + step * pose
    if not kind:
        return [body + 6 * y for y in range(32)]
    head = HEADS + ((kind - 1) // 2 * 4 + HEAD_OF[pose]) * HEAD
    return [head + 6 * y for y in range(8)] + [body + 6 * y for y in range(24)]


def decode(peek, kind, pose):
    """-> 32 rows of 24: 0 nothing, 1 body (the ink), 2 inside (a light dot of the mask)"""
    out = []
    for a in rows_of(kind, pose):
        r = []
        for c in range(0, 6, 2):
            m, k = peek(a + c), peek(a + c + 1)
            r += [1 if k >> b & 1 else 0 if m >> 7 - b & 1 else 2 for b in range(8)]        # the ink byte is stored turned round
        out.append(r)
    return out


def lined(rows):
    """A margin of one dot, and 3 for the line in it: the empty dots right above, below, left and right of the person."""
    w = len(rows[0]) + 2
    out = [[0] * w] + [[0] + r + [0] for r in rows] + [[0] * w]
    solid = {(y, x) for y, r in enumerate(out) for x, v in enumerate(r) if v}
    for y, x in solid:
        for b, a in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if not out[b][a]:
                out[b][a] = 3
    return out


def paint_entry(colour):
    """A painter's colour -> a palette entry that shows it, or the nearest one."""
    if colour > 255:                                    # not-address: black, as 0 is the figure's own colour
        return BLACK_AT
    c = colour - 2 if colour == TRANS else colour
    return c & ~0x01 if c & 0x21 == 0x21 else c         # not-address: the lowest bit of blue


def pictures(peek, cmap=None):
    """-> {(type, pose): 34 x 26 dots as palette entries}"""
    out = {}
    for t, k in enumerate(KINDS):
        for n in range(8):
            shape = lined(decode(peek, t, n))
            rows = [[ENTRY[k, PARTS[v - 1]] if v else 0 for v in r] for r in shape]
            for y in range(32):
                for i in range(3):
                    paint = (cmap or {}).get('%s:%d:%d:%d' % (k, n, y, i))
                    for x, c in enumerate(paint[2] if paint else ()):
                        if c and shape[y + 1][8 * i + x + 1] in (1, 2):
                            rows[y + 1][8 * i + x + 1] = paint_entry(c)
            out[t, n] = bytes(v for r in rows for v in r)
    return out


def paper_colour(n):
    """A paper 0-7, 8-15 bright, as a Layer 2 colour: level 7 of 7 when bright, else 5 (blue: 3 or 2 of 3)."""
    r, g, b = n >> 1 & 1, n >> 2 & 1, n & 1
    c = r * 0xE0 + g * 0x1C + b * 3 if n & 8 else r * 0xA0 + g * 0x14 + b * 2     # not-address: colours
    return 0xE7 if c == TRANS else c                    # not-address: beside the transparent colour


def load_colours():
    from . import coloursheet, recolour as rc
    return coloursheet.load(rc.build_colours_path(COLOURS))


def _rom():
    """The 128K's ROM 1, whose font the game prints with."""
    from skoolkit import ROM128, read_bin_file
    return bytes(read_bin_file(ROM128[1], hwaddr.BANK_SIZE))


# ---- the patch --------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Complete Bastard people -> two Layer 2 pictures in the game\'s own drawing order (hooks in a slot-1 RAM page)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr, max_tail = TAIL, TAIL_ROOM
    altrom = (ORG, ORG)                 # Sinclair's ROM in slot 0; slot 1 is the RAM page
    ram_slot1_after_alt = True

    def __init__(self, prof=None, outline=True, black=False, cmap=None, poke=None):
        """outline False: no line added round anybody; black: all guests as Adrian; poke: {label or (label, offset): bytes} for a
        broken build."""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.outline, self.black = outline, black
        self.cmap = load_colours() if cmap is None else cmap
        code = bytearray.fromhex(h['code'])
        for k, v in (poke or {}).items():
            at = (y[k] if isinstance(k, str) else y[k[0]] + k[1]) - ORG
            code[at:at + len(v)] = v
        self.code = bytes(code)
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = y['setup']
        self.slot1 = (PG_HOOK, y['regs'])
        self.sites = [(S(name), T.expected(name)[:3], bytes((op,)) + y[sym].to_bytes(2, 'little')) for name, sym, op in HOOKS]
        self.extra_banks = {}

    def follow(self):
        """The entries that show the room's paper: the light dots of a black figure and the line round everybody."""
        dark = KINDS if self.black else KINDS[:1]
        return bytes(ENTRY[k, p] for k in KINDS for p in ('inside', 'line') if (k in dark if p == 'inside' else self.outline))

    def palette(self, paper):
        pal = bytearray(range(256))
        for i, k in enumerate(KINDS):
            pal[ENTRY[k, 'body']] = BLACK if self.black else BODY[i]
            pal[ENTRY[k, 'inside']], pal[ENTRY[k, 'line']] = LIGHT, TRANS
        for e in self.follow():
            pal[e] = paper
        pal[0], pal[BLACK_AT] = TRANS, BLACK
        return bytes(pal)

    def make(self, peek):
        """The hooks' page and the pictures' pages from the unpatched game."""
        y, page = self.syms, bytearray(PAGE)
        page[:len(self.code)] = self.code
        page[ROM_KEEPS - ORG:] = _rom()[ROM_KEEPS:]
        put = lambda sym, data, off=0: page.__setitem__(slice(y[sym] - ORG + off, y[sym] - ORG + off + len(data)), data)
        self.pics = pictures(peek, self.cmap)
        size, each = 34 * 26, 9
        self.art = [b''.join(self.pics[divmod(n, 8)] for n in range(i, min(i + each, 8 * len(KINDS)))).ljust(PAGE, b'\0')
                    for i in range(0, 8 * len(KINDS), each)]
        dirs = bytearray(b'\xff' * 64 * len(KINDS))    # not-address: 8 poses with 4 heads each: a page, a number
        for t in range(len(KINDS)):
            for n in range(8):
                head = (0, 3, 2, 1)[HEAD_OF[n]] if t else 0             # bits 4-5 of the head's offset
                at = 64 * t + 8 * n + 2 * head                          # not-address: a table row
                dirs[at:at + 2] = bytes(divmod(8 * t + n, each))
        if size * each > PAGE:
            raise ValueError('the pictures do not fit')
        put('dirs', dirs)
        put('groups', b''.join((a + s * n).to_bytes(2, 'little') for a, s in POSES for n in range(8)))
        put('papers', bytes(paper_colour(n) for n in range(16)))
        put('follow', self.follow() + b'\0')
        rev = lambda b: int('{:08b}'.format(b)[::-1], 2)
        put('door', b''.join(bytes((m, rev(k))) for r in door_rows(peek) for m, k in r))
        a, b = (peek(c) for c in PAPERS)
        paper = [c >> 3 & 15 for c in (a, b)]
        colour = paper_colour(paper[0]) if paper[0] == paper[1] else TRANS
        put('v_ink', bytes(int(c & 7 == c >> 3 & 7) for c in (a, b)))
        put('v_pap', bytes(paper))
        put('v_mixed', bytes((int(paper[0] != paper[1]),)))
        put('v_fcol', bytes((colour,)))
        put('pal', self.palette(colour))
        self.page = bytes(page)
        return self

    def apply(self, snap):
        if not is_complete_bastard(snap):
            raise ValueError('Not the supported Complete Bastard snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(bytes(n) + snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            if bytes(ram[a:a + 3]) != old:
                raise ValueError('unexpected code at %04X' % a)
        self.make(bytes(ram).__getitem__)
        for a, _old, new in self.sites:
            ram[a:a + 3] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * n:k * n + n]) for k in (1, 2, 3))
        self.extra_banks = {PG_HOOK // 2: self.page + bytes(PAGE)}
        self.extra_banks.update(self.artbanks())

    def artbanks(self):
        a = b''.join(self.art)
        n = hwaddr.BANK_SIZE
        a += bytes(-len(a) % n)
        return {PG_ART // 2 + k // n: a[k:k + n] for k in range(0, len(a), n)}


def door_rows(peek):
    """The doorway's 45 rows of 5 (mask, ink) as the game's table and its three loops give them."""
    a = P['door.table']
    rows = [a + 6 * n for n in range(6)] + [a + 36] * 38 + [a + 42]              # not-address: lengths
    return [[(peek(r + 2 * j), peek(r + 2 * j + 1)) for j in (0, 1, 1, 1, 2)] for r in rows]


# ---- what a skipped plot owes -------------------------------------------------------------------------------------------
def skipped(mirrored, typ, rows, pic, bc):
    """-> dict t, r, a, f, bc, de, hl, ix_low. typ 0: one plot of `rows` rows (the caller's IXL); typ 1-16: a head of 8 rows
    and a body of 24, IXL set by the game. `pic`: the address just after the picture's header byte, for types 1-16 the BODY's
    (the head's own picture does not show in the result: the body is plotted last). `bc`: the buffer place on entry."""
    pre_t, pre_r = (73, 10) if mirrored else (61, 8)      # DI ... the first row, and LD SP / EI / RET
    plot = lambda n: (pre_t + 174 * n, pre_r + 29 * n)
    if typ == 0:
        t, r = plot(rows)
        t, r, total, last = t + 46, r + 5, rows, rows
    else:
        (th, rh), (tb, rb) = plot(8), plot(24)
        t = 41 + 238 + th + (33 if mirrored else 21) + tb
        r = 5 + 26 + rh + (5 if mirrored else 3) + rb
        total, last = 32, 24
    end = (bc + ROW * total + 2 * mirrored) & 0xFFFF
    # the last row: LD A,n / ADD A,C / LD C,A / ADC A,B / SUB C / LD B,A, then DEC IXl to zero (keeps only the carry)
    step = 28 if mirrored else 24
    c0 = (end - step) & 0xFF
    b0 = (end - step) >> 8 & 0xFF
    c1, cy = (c0 + step) & 0xFF, (c0 + step) >> 8
    f = 0x42 | (1 if ((c1 + b0 + cy) & 0xFF) < c1 else 0)
    return {'t': t, 'r': r, 'a': end >> 8, 'f': f, 'bc': end, 'ix_low': 0,
            'de_at': (pic + 6 * last - 2) & 0xFFFF, 'h': 0xFD, 'l_from': 'e' if mirrored else 'd'}


# ---- unit cases ---------------------------------------------------------------------------------------------------------
def _plot(mem, mirrored, typ, rows, pic, bc, variant):
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import A, B, C, D, E, F, H, L, IXl, PC, R, SP, T
    m = bytearray(mem)
    m[P['var.kind']] = typ
    m[P['var.head']:P['var.head'] + 2] = variant.to_bytes(2, 'little')
    m[pic - 1] = 0                                        # a header byte other than 1: three columns
    start, sp, out = P['plot.mirror.entry' if mirrored else 'plot.plain.entry'], 0x6137, 0x5B00       # not-address: the game's stack, a way out
    m[sp:sp + 2] = out.to_bytes(2, 'little')
    sim = Simulator(m, {'SP': sp, 'PC': start, 'BC': bc, 'HL': pic - 1, 'IXl': rows}, state={'iff': 1})
    reg = sim.registers
    for _ in range(3):
        sim.opcodes[sim.memory[reg[PC]]]()
    t0, r0 = reg[T], reg[R]
    for _ in range(100000):
        if reg[PC] == out:
            break
        sim.opcodes[sim.memory[reg[PC]]]()
    got = {'t': reg[T] - t0, 'r': (reg[R] - r0) & 0x7F, 'a': reg[A], 'f': reg[F], 'bc': reg[C] | reg[B] << 8,
           'ix_low': reg[IXl], 'de': reg[E] | reg[D] << 8, 'h': reg[H], 'l': reg[L], 'sp': reg[SP]}
    return got, sim.memory


def plot_cases(mem, trials=40):
    """-> (cases, list of differences). `mem`: the game's 64K."""
    rnd, n, bad = random.Random(1), 0, []
    bodies = [[first + step * i for i in range(8)] for first, step in POSES]
    for mirrored in (False, True):
        for typ in range(17):
            for k in range(trials):
                rows = (1, 2, 7, 24, 32, 56)[k % 6] if typ == 0 else 32
                pic = rnd.choice(bodies[0 if typ == 0 else 1 if typ <= 8 else 2])
                bc = BUF + rnd.randrange(3, 20) + ROW * rnd.randrange(0, 56)
                want = skipped(mirrored, typ, rows, pic, bc)
                got, m = _plot(mem, mirrored, typ, rows, pic, bc, 0x31 * rnd.randrange(8))
                de = m[want['de_at']] | m[want['de_at'] + 1] << 8
                exp = {x: want[x] for x in ('a', 'f', 'bc', 'ix_low', 'h', 't')}
                exp.update(r=want['r'] & 0x7F, de=de, l=de & 0xFF if mirrored else de >> 8, sp=0x6139)      # not-address: the stack a RET later
                n += 1
                if got != exp:
                    bad.append((mirrored, typ, rows, hex(bc), {x: (got[x], exp[x]) for x in exp if got[x] != exp[x]}))
    return n, bad


# ---- the machines -------------------------------------------------------------------------------------------------------
RA, RF, RB, RC, RD, RE, RH, RL, RIXH, RIXL, RSP, RPC, RT, RIFF = 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 24, 25, 26      # not-address: SkoolKit's register numbers
MAIN = tuple(range(8)) + tuple(range(16, 24))           # AF, BC, DE, HL and the second set
KEPT = (8, 10, 11, RSP, 14, 27)                         # IXh, IY, SP, I, interrupt mode
CMP = MAIN + KEPT + (RIFF,)                             # not compared: T, MEMPTR, and R (read once, before the start state)
STOPAT = 0x5BFC                                         # not-address: a return address of a unit case, never run
ALL = 0x10000                                           # not-address: 64K
FAST28 = 8.0, 6.4                                       # 28 MHz; the same where memory waits: the start-up tells the hooks which
HALT = 0x76                                             # not-address: an instruction
SYSVARS = 0x5C00, 0x5CC0                                # not-address: what the ROM's interrupt routine may write


class Next(hooklib.NextModel):
    """NextRegs, the 8K slots 0, 6 and 7, Layer 2 with its window."""

    def __init__(self, sim, pages, **k):
        self.pages, self.slots = pages, {0: 0xFF, 6: 0, 7: 1}           # not-address: 0xFF: the ROM
        self.colours, self.pal_at, self.clip, self.clip_at, self.shows = [0] * 256, 0, [0] * 4, 0, False
        self.rom_back = False
        hooklib.NextModel.__init__(self, sim, **k)

    def nextreg(self, reg, v):
        if hwaddr.NR_MMU0 <= reg < hwaddr.NR_MMU0 + 8:
            slot, m = reg - hwaddr.NR_MMU0, self.sim.memory
            if slot == 1 and v == 0xFF:                     # not-address: the ROM comes back: the last thing the hooks do
                self.rom_back = True
            elif slot not in self.slots or v not in self.pages:
                self.c['an unknown page or slot!'] += 1
            elif v != self.slots[slot]:
                if v in self.slots.values():
                    self.c['one page in two slots!'] += 1
                at = slice(slot * PAGE, slot * PAGE + PAGE)
                self.pages[self.slots[slot]] = m[at]
                m[at] = self.pages[v]
                self.slots[slot] = v
        elif reg == 0x40:                                   # not-address: NextReg numbers here and below
            self.pal_at = v
        elif reg == 0x41:
            self.colours[self.pal_at] = v
            self.pal_at = self.pal_at + 1 & 255
        elif reg == 0x1C:
            self.clip_at = 0
        elif reg == 0x18:
            self.clip[self.clip_at] = v
            self.clip_at = self.clip_at + 1 & 3
        hooklib.NextModel.nextreg(self, reg, v)

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_LAYER2:
            self.shows = bool(value & 2)
            if value & ~2:
                self.c['a Layer 2 mapping!'] += 1
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)


class Machine:
    """The original (patch None) or the build from the same memory and registers."""

    def __init__(self, patch, mem, speed=0, waits=False):
        from .build import rom48
        from .sk import rw_simulator
        from skoolkit.simulator import Simulator
        rom = rom48()
        self.patch = patch
        m = list(rom) + list(mem[hwaddr.SCREEN:ALL])
        self.sim = (Simulator if patch is None else rw_simulator())(m, dict())
        self.sim.low_writes = patch is not None
        self.mem, self.R, self.nx, self.caller = self.sim.memory, self.sim.registers, None, speed
        self.bad, self.total, self.waited = [], 0, None
        if patch is not None:
            pages = {PG_L2 + i: [0] * PAGE for i in range(8)}
            pages.update({PG_ART + i: list(p) for i, p in enumerate(patch.art)})
            pages.update({0xFF: list(rom[:PAGE]), 0: None, 1: None})             # not-address: the ROM's page number
            self.mem[ORG:ORG + PAGE] = list(patch.page)
            self.mem[patch.syms['v_mem']] = int(not waits)
            self.nx = Next(self.sim, pages, speed=speed, fast=FAST28[waits])
            self.sites = [(a, list(new)) for a, _o, new in patch.sites]

    def load(self, mem, regs):
        self.mem[hwaddr.SCREEN:ALL] = mem[hwaddr.SCREEN:ALL]
        t = self.R[RT]
        self.R[:] = list(regs)[:len(self.R)]
        self.R[RT] = t
        if self.patch is not None:
            for a, new in self.sites:
                self.mem[a:a + 3] = new

    def now(self):
        return self.nx.now() if self.nx else self.R[RT]

    def interrupt(self):
        """The ROM's IM 1 routine from here to its RET."""
        R, m = self.R, self.mem
        sp, back = R[RSP], R[RPC]
        if self.nx is not None and self.nx.slots[0] != 0xFF:            # not-address: the ROM
            self.bad.append('interrupt: no ROM in slot 0')
            return
        R[RSP] = sp - 2 & 0xFFFF                            # not-address: 16 bits
        m[R[RSP]], m[R[RSP] + 1] = back & 255, back >> 8
        R[RPC], R[RIFF] = 0x38, 0                           # not-address: IM 1
        for _n in range(20000):                             # not-address: an instruction budget
            if R[RPC] == back and R[RSP] == sp:
                return
            self.sim.opcodes[m[R[RPC]]]()
        self.bad.append('interrupt: the routine does not come back')

    def run(self, stop, sp, limit=4000000, watch=(), see=None, inject=None):
        """On to stop with this stack pointer -> T at 3.5 MHz without the time in a HALT, or None. inject: an interrupt at the first
        instruction from that one on that lets it in. waited: T up to the last HALT."""
        R, ops, m = self.R, self.sim.opcodes, self.mem
        t0, self.waited = self.now(), None
        for n in range(limit):                              # not-address: an instruction budget
            pc = R[RPC]
            if pc == stop and R[RSP] == sp:
                t = self.now() - t0
                self.total += t
                return t
            if pc in watch:
                see(pc, R, m)
            if inject is not None and n >= inject and R[RIFF]:
                inject = None
                self.interrupt()
            if m[pc] == HALT:
                self.waited = self.now() - t0
                R[RPC] = pc + 1
                if inject is None:
                    self.interrupt()
                continue
            ops[m[pc]]()
        return None

    def view(self):
        """Layer 2 as the registers show it: 192 x 256 palette entries (0 = nothing)."""
        nx, np = self.nx, _np()
        a = np.zeros((192, 256), np.uint8)
        if nx.shows and not nx.nr.get(0x15, 0) & 0x1C:      # not-address: NextReg 0x15: Layer 2 on top
            first = 2 * nx.nr.get(0x12, 0)                  # not-address: NextReg 0x12: its 16K bank
            for i in range(4):
                p = nx.pages.get(first + i)
                if p is not None:
                    a[32 * i:32 * i + 32] = np.array(p, np.uint8).reshape(32, 256)
        x1, x2, y1, y2 = nx.clip
        a[:, :x1] = 0
        a[:, x2 + 1:] = 0
        a[:y1] = 0
        a[y2 + 1:] = 0
        return a


def _np():
    import numpy
    return numpy


# ---- what the original shows, from its own masks and order ------------------------------------------------------------------
class Truth:
    def __init__(self, patch):
        np = _np()
        self.np, self.patch = np, patch
        self.rev = np.array([int('{:08b}'.format(i)[::-1], 2) for i in range(256)], np.uint8)
        self.full = np.zeros((128, 264), np.uint8)          # not-address: the original's picture, bits
        self.room = np.zeros((128, 264), np.uint8)          # not-address: the same without people
        self.next = np.zeros((128, 264), np.uint8)          # not-address: the people as palette entries
        self.shown = np.zeros((192, 256), np.uint8)
        self.owner, self.who = np.zeros((128, 264), np.uint16), []       # not-address: which person drew each dot of next
        self.shown_owner = np.zeros((192, 256), np.uint16)
        self.ink, self.wiped, self.paper, self.seen = [0, 0], [0, 0], None, {}
        self.c = collections.Counter()
        self.forms = set()

    def colours(self, m):
        a = [m[c] for c in PAPERS]
        self.ink = [int(c & 7 == c >> 3 & 7) for c in a]
        now = [self.paper[i] if self.paper and self.ink[i] else c >> 3 & 15 for i, c in enumerate(a)]
        self.paper = now

    def pairs(self, m, rows, wide, mirrored):
        """Rows of mask and ink bytes -> (what is written, the ink), dots; the plotters 0xBF9F and 0xC003 in two lines."""
        np = self.np
        d = np.array([m[a:a + 2 * wide] for a in rows], np.uint8).reshape(len(rows), wide, 2)
        keep, ink = d[:, :, 0], self.rev[d[:, :, 1]]
        if mirrored:
            keep, ink = self.rev[keep][:, ::-1], self.rev[ink][:, ::-1]
        ink = np.unpackbits(ink, axis=1)
        return (np.unpackbits(keep, axis=1) == 0) | (ink == 1), ink

    def lay(self, row, x, solid, ink, who):
        """who None: a thing or a doorway"""
        for i in range(len(solid)):
            r = row + i
            if not 0 <= r < 2 * HALF:
                break
            y, q = r + TOP + 8 * (r >= HALF), slice(x, x + solid.shape[1])
            for a in (self.full, self.room) if who is None else (self.full,):
                a[y, q] = self.np.where(solid[i], ink[i], a[y, q])
            if who is None:
                self.next[y, q][solid[i]] = 0
                self.owner[y, q][solid[i]] = 0

    def person(self, row, x, solid, ink, kind):
        """The three parts: ink, light dots, and the line round both, which stays in the person's own half."""
        np = self.np
        self.lay(row, x, solid, ink, kind)
        s, i = np.pad(solid, 1), np.pad(ink == 1, 1)
        g = np.pad(s, 1)
        line = (g[:-2, 1:-1] | g[2:, 1:-1] | g[1:-1, :-2] | g[1:-1, 2:]) & ~s
        a = np.zeros(s.shape, np.uint8)
        for part, where in (('body', i), ('inside', s & ~i), ('line', line)):
            a[where] = ENTRY[KINDS[kind], part]
        half = row // HALF
        self.who.append((KINDS[kind], row, x))
        for n in range(len(a)):
            r = row - 1 + n
            if r // HALF == half:
                to = self.next[r + TOP + 8 * half, x - 1:x - 1 + a.shape[1]]
                to[a[n] > 0] = a[n][a[n] > 0]
                self.owner[r + TOP + 8 * half, x - 1:x - 1 + a.shape[1]][a[n] > 0] = len(self.who)

    def see(self, pc, R, m):
        """One step of the original, as it runs."""
        w = lambda h, low: R[h] << 8 | R[low]
        if pc == P['half.begin']:
            if w(RH, RL) == BUF:
                b = self.np.array(m[BUF:BUF + 2 * HALF * ROW], self.np.uint8).reshape(2 * HALF, ROW)
                bits = self.np.unpackbits(b, axis=1)
                for r in range(2 * HALF):
                    self.full[r + TOP + 8 * (r >= HALF), 16:224] = bits[r]           # not-address: columns
                self.room[:] = self.full
                self.next[:] = 0
                self.owner[:], self.who = 0, []
            return
        row, col = divmod(w(RB, RC) - BUF, ROW)
        x = 8 * col + 16                                    # not-address: columns
        if pc == P['door.draw']:
            q = self.np.array(door_rows(m.__getitem__), self.np.uint8)
            ink = self.np.unpackbits(q[:, :, 1], axis=1)
            self.lay(row, x, (self.np.unpackbits(q[:, :, 0], axis=1) == 0) | (ink == 1), ink, None)
            self.c['doorways'] += 1
            return
        kind, mirrored, at = m[P['var.kind']], pc == P['plot.mirror.entry'], w(RH, RL)
        wide = 2 if m[at] == 1 else 3
        if kind >= len(KINDS):
            self.lay(row, x, *self.pairs(m, [at + 1 + 2 * wide * i for i in range(R[RIXL])], wide, mirrored), None)
            self.c['things'] += 1
            return
        rows = [at + 1 + 6 * i for i in range(24 if kind else R[RIXL])]
        if kind:
            head = HEADS + (kind - 1) // 2 * 4 * HEAD + (m[P['var.head']] | m[P['var.head'] + 1] << 8)
            rows = [head + 6 * i for i in range(8)] + rows
        self.c['people'] += 1
        self.c[KINDS[kind]] += 1
        self.forms.add((kind, at, mirrored))
        solid, ink = self.pairs(m, rows, 3, mirrored)
        self.person(row, x, solid, ink, kind)

    def show(self):
        a = self.np.zeros((192, 256), self.np.uint8)
        a[TOP:BOTTOM, LEFT:RIGHT] = self.next[TOP:BOTTOM, LEFT:RIGHT]
        a[64:72] = 0                                        # not-address: the lines between the halves
        self.shown = a
        self.shown_owner[:] = 0
        self.shown_owner[TOP:BOTTOM, LEFT:RIGHT] = self.owner[TOP:BOTTOM, LEFT:RIGHT]
        self.wiped = [0, 0]

    def figures(self, view):
        """The people the original shows (those with a dot in the picture) and those whose every such dot Layer 2 holds."""
        want = self.now()
        on = {int(i): self.who[i - 1] + (int(i),) for i in self.np.unique(self.shown_owner[want > 0]) if i}
        dots = {i: (self.shown_owner == i) & (want > 0) for i in on}
        return list(on.values()), [on[i] for i in on if (view[dots[i]] == want[dots[i]]).all()]

    def now(self):
        a = self.shown.copy()
        for i, q in enumerate((slice(0, 64), slice(64, 128))):          # not-address: lines
            if self.ink[i] or self.wiped[i]:
                a[q] = 0
        return a


WATCH = frozenset(P[n] for n in ('half.begin', 'plot.plain.entry', 'plot.mirror.entry', 'door.draw'))
# where: (kind, last instruction; None: its return)
EVENTS = {P['halves.first']: ('pass', P['pass.done']), P['wipe.lower']: ('wipe', P['wipe.done']),
          P['wipe.upper.call']: ('wipe upper', P['wipe.upper.done']), P['letters.begin']: ('letters', None),
          P['colour.fill']: ('colour', None)}
SPARE = 1.0005                                          # a pass against the original's: the bound of its time (memory waits of the
                                                        # original's plots, some 200 T each, are not in the model)
HIDES = 1300                                            # T the hooks that hide or show a half may take (all guests black: 34 colours to set)


class Pair:
    """The original and the build side by side, and what must be seen."""

    def __init__(self, patch, mem, speed=0, waits=False):
        self.patch, self.speed = patch, speed
        self.o, self.b = Machine(None, mem), Machine(patch, mem, speed, waits)
        self.truth = Truth(patch)
        self.t = collections.defaultdict(lambda: [0, 0, 0])
        self.worst, self.slowest, self.owed, self.tail = [9, 0], 0, 0, None
        self.setup()

    def setup(self):
        """The start-up's registers; its clearing is the zeros of the model's pages."""
        b, code, i = self.b, self.patch.stub_extra, 0
        hold = b.nx.nr[7]
        while i < len(code) - 3:
            if code[i] == 0xED and code[i + 1] == 0x91:     # not-address: NEXTREG n,n
                if code[i + 2] not in (0x07, 0x55, 0x40):   # not-address: speed, slot 5, palette index
                    b.nx.nextreg(code[i + 2], code[i + 3])
                i += 4
            else:
                i += 1
        at = self.patch.syms['pal'] - ORG
        b.nx.colours = list(self.patch.page[at:at + 256])
        b.nx.shows = True
        b.nx.set_speed(hold)

    def event(self, pc, R, mem, inject=None):
        """One of EVENTS from the replay's state -> a list of faults."""
        kind, stop = EVENTS[pc]
        self.o.load(mem, R)
        self.b.load(mem, R)
        if self.truth.paper is None:
            self.truth.colours(mem)
        return self.step(kind, pc, stop, inject)

    def step(self, kind, pc, stop, inject=None, set_=(), poke=()):
        """The same from the state the two machines are in. set_: registers, poke: (address, value)."""
        o, b, tr = self.o, self.b, self.truth
        for q in (o, b):
            for r, v in set_:
                q.R[r] = v
            for a, v in poke:
                q.mem[a] = v
            q.R[RPC] = pc
        sp = o.R[RSP]
        if stop is None:
            stop, sp = o.mem[sp] | o.mem[sp + 1] << 8, sp + 2
        elif kind == 'plot':
            sp += 2
        to = o.run(stop, sp, watch=WATCH, see=tr.see)
        tb = b.run(stop, sp, inject=inject)
        if to is None or tb is None:
            return ['%s: does not come to its end: %s (at %04X)' % (kind, 'the original' if to is None else 'the build', b.R[RPC])]
        if kind in ('pass', 'copy'):
            tr.show()
        elif kind == 'wipe':
            tr.wiped[1] = 1
        elif kind == 'wipe upper':
            tr.wiped[0] = 1
        elif kind in ('letters', 'colour'):
            tr.colours(o.mem)
        why = self.compare(kind, sp, inject is not None)
        s = self.t[kind]
        s[0] += to
        s[1] += tb
        s[2] += 1
        if inject is None and not self.speed:
            self.time(kind, to, tb, why)
        return why

    def time(self, kind, to, tb, why):
        o, b = self.o, self.b
        if kind == 'pass':
            # from the wait of the pass before to its own: what the hooks did behind that copy counts here
            tail, self.tail = self.tail, tb - b.waited - to + o.waited
            if tail is None:                                # the first one: nothing of the pass before is known
                return
            took = b.waited + tail
            q = took / o.waited
            self.worst = [min(self.worst[0], q), max(self.worst[1], q)]
            self.slowest = max(self.slowest, took - o.waited - self.owed)
            if took > o.waited * SPARE + self.owed:
                why.append('pass: too slow (%d T for %d)' % (took, o.waited))
            if took < o.waited * 0.975 - 1000:              # not-address: T
                why.append('pass: too fast (%d T for %d)' % (took, o.waited))
            self.owed = 0
        elif kind not in ('plot', 'copy', 'clear'):
            self.owed += max(0, tb - to)
            if tb - to > HIDES:
                why.append('%s: too slow (%d T for %d)' % (kind, tb, to))

    def compare(self, kind, sp, irq):
        o, b, tr, np = self.o, self.b, self.truth, self.truth.np
        why = ['%s: %s' % (kind, w) for w in b.bad]
        b.bad = []
        # behind a plot, a doorway and the copy the game loads AF, BC, DE, HL and IXl anew, behind the copy also BC' and DE', which hold
        # bytes of the buffer (verify goes on with the build's: proved there)
        regs = CMP if kind not in ('plot', 'pass', 'copy') else KEPT + (RIFF, 16, 17, 22, 23) + ((18, 19, 20, 21) if kind == 'plot' else ())
        why += ['%s: a register (%d: %02X, original %02X)' % (kind, r, b.R[r], o.R[r]) for r in regs if b.R[r] != o.R[r]]
        base = hwaddr.SCREEN
        x, y = (np.frombuffer(bytes(q.mem[base:ALL]), np.uint8) for q in (o, b))
        d = x != y
        for a, _new in b.sites:
            d[a - base:a + 3 - base] = False
        d[max(sp - 80, 0) - base:sp - base] = False             # not-address: bytes below the stack
        d[SYSVARS[0] - base:SYSVARS[1] - base] = False
        edge = BUF - base
        d[edge:edge + 2 * HALF * ROW + 2] &= kind == 'pass'     # the buffer: compared where it is clear again, but for the two hidden
        m = d[edge:edge + 2 * HALF * ROW].reshape(2 * HALF, ROW)          # bytes of a row, which nobody clears
        m[:, :2] = False
        d[edge + 2 * HALF * ROW:edge + 2 * HALF * ROW + 2] = False
        rows = _view_rows() - base
        d[rows] = False
        if d.any():
            a = int(np.nonzero(d)[0][0])
            why.append('%s: memory differs (%d places, first %04X: %02X, original %02X)' % (kind, int(d.sum()), a + base, y[a], x[a]))
        if kind in ('pass', 'copy'):
            mixed = tr.paper[0] != tr.paper[1]
            lines = [n for n in range(TOP, BOTTOM) if not 64 <= n < 72]           # not-address: lines
            for q, want, what in ((x, tr.full, "original's picture is not its people, things and doorways"),
                                  (y, tr.full if mixed else tr.room, 'screen does not hold the bare room')):
                got = np.unpackbits(q[rows], axis=1)
                diff = int((got != want[lines][:, LEFT:RIGHT]).sum())
                if diff:
                    why.append('%s: the %s (%d dots)' % (kind, what, diff))
        if kind != 'plot':
            v, w = b.view(), tr.now()
            at = np.argwhere(v != w)
            if len(at):
                y, x = at[0]
                why.append('%s: Layer 2 differs (%d dots, first line %d x %d: entry %02X for %02X)' % (
                    kind, len(at), y, x, v[y, x], w[y, x]))
            want = TRANS if tr.paper[0] != tr.paper[1] else paper_colour(tr.paper[0])
            wrong = [e for e in self.patch.follow() if b.nx.colours[e] != want]
            if wrong:
                why.append('%s: the paper dots of the black figures have colour %02X, not %02X' % (kind, b.nx.colours[wrong[0]], want))
        if b.nx.nr[hwaddr.NR_TURBO] & 3 != self.speed:
            why.append('%s: speed not restored' % kind)
            b.nx.set_speed(self.speed)
        if b.nx.slots != {0: 0xFF, 6: 0, 7: 1}:                 # not-address: the ROM and the game's own pages
            why.append('%s: a slot not given back' % kind)
        for k in [k for k in b.nx.c if k.endswith('!')]:
            why.append('%s: %s' % (kind, k))
            del b.nx.c[k]
        return why


_ROWS = []


def _view_rows():
    """The screen addresses of the view, line by line."""
    if not _ROWS:
        np = _np()
        _ROWS.append(np.array([[hwaddr.SCREEN + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) + x      # not-address: screen layout
                                for x in range(LEFT // 8, RIGHT // 8)] for y in range(TOP, BOTTOM) if not 64 <= y < 72]))
    return _ROWS[0]


# ---- the recording ---------------------------------------------------------------------------------------------------------
class _Hooks:
    """What simrun.play_rzx calls."""

    def __init__(self, patch, collect=0, progress=None):
        self.patch, self.collect, self.progress = patch, collect, progress
        self.c, self.ex, self.states = collections.Counter(), collections.defaultdict(list), []
        self.frame, self.pair, self.last, self.then = 0, None, 0, None
        self.seen = spritecheck.Passes()
        self.inter = {a + k for a, _o, _n in patch.sites for k in (1, 2)}

    def on_sim(self, sim):
        self.R, self.mem = sim.registers, sim.memory

    def flat(self):
        m = getattr(self.mem, 'memory', None)               # a 128K's memory: the four banks in place
        return [b for k in m[:4] for b in k] if m else self.mem

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 4:
            self.ex[k].append((self.frame,) + tuple(info))

    def on_desync(self, *a):
        self.fail('the replay lost its track', a[:2])

    def on_frame(self, n):
        self.frame = n
        if self.progress and n % 1000 == 0:
            self.progress(n, self.c)

    def before(self, pc):
        if self.then and pc == self.then[0] and self.R[RSP] == self.then[1]:
            for r, v in zip(MAIN, self.then[2]):                # the replay goes on with the build's registers
                self.R[r] = v
            self.then = None
        last, self.last = self.last, pc
        # a RET of the ROM's interrupt routine into the middle of the original's instructions is no jump of the game
        if pc in self.inter and not 0 < pc - last < 3 and last not in self.inter and last >= hwaddr.SCREEN and not P['colour.fill'] < last < S('local.colour.done'):
            self.fail('jump into a patched instruction', (hex(last), hex(pc)))
        if pc not in EVENTS:
            return
        mem, c = self.flat(), self.c
        if self.pair is None:
            self.patch.make(mem.__getitem__)
            self.pair = Pair(self.patch, mem)
        kind, stop = EVENTS[pc]
        c['%s events' % kind] += 1
        if kind == 'pass' and len(self.states) < self.collect and c['pass events'] % 61 == 1:        # not-address: a stride
            self.states.append((list(self.R), bytes(mem[hwaddr.SCREEN:])))
        people = self.pair.truth.c['people']
        for w in self.pair.event(pc, self.R, mem):
            self.fail(w.split(' (')[0].split(':')[0] + ':' + w.split(':')[1][:50].split('(')[0], (w,))
        if kind == 'pass':
            c['most people in a picture'] = max(c['most people in a picture'], self.pair.truth.c['people'] - people)
            self.then = (stop, self.R[RSP], [self.pair.b.R[r] for r in MAIN])
            self.seen.add(self.frame, *self.pair.truth.figures(self.pair.b.view()))
            k = self.pair.truth.now() > 0
            c['figure dots compared'] += int(k.sum())
            c['visible colour cells checked'] += int(k.reshape(24, 8, 32, 8).any(axis=(1, 3)).sum())


def hook_times(checker):
    """-> T of the original and of the build in every hooked stretch so far, the wait for the interrupt left out."""
    p = checker.pair
    return (p.o.total, p.b.total) if p else (0, 0)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, seen=None):
    """-> (Counter, examples, states of passes for the unit cases, the Pair)"""
    from .simrun import play_rzx
    h = _Hooks(patch, collect, progress)
    h.seen = h.seen if seen is None else seen
    h.c['frames'] = play_rzx(rzx_path, h, stop=stop)
    if h.pair:
        h.c.update(h.pair.truth.c)
        h.c['forms seen'] = len(h.pair.truth.forms)
    return h.c, dict(h.ex), h.states, h.pair


# ---- unit cases --------------------------------------------------------------------------------------------------------------
class Bench:
    """Pictures made piece by piece from a state of the recording (a pass begins: the buffer is clear)."""

    def __init__(self, patch, state, speed=0, waits=False):
        self.regs, ram = state
        self.mem = [0] * hwaddr.SCREEN + list(ram)
        patch.make(self.mem.__getitem__)
        self.patch, self.pair, self.why = patch, Pair(patch, self.mem, speed, waits), []
        self.sp = self.regs[RSP] - 40                       # not-address: room below the state's own stack
        self.pair.truth.colours(self.mem)
        for q in (self.pair.o, self.pair.b):
            q.load(self.mem, self.regs)

    def step(self, kind, pc, stop=STOPAT, set_=(), poke=(), inject=None):
        for q in (self.pair.o, self.pair.b):                # every piece from the state's own registers, with a return address
            t = q.R[RT]
            q.R[:] = list(self.regs)[:len(q.R)]
            q.R[RT], q.R[RSP], q.R[RIFF] = t, self.sp, int(kind != 'copy')         # the copy stands behind a DI
            q.mem[self.sp:self.sp + 2] = [STOPAT & 255, STOPAT >> 8]
        self.why += self.pair.step(kind, pc, None if kind == 'copy' else stop, inject, set_, poke)

    def begin(self):
        self.step('clear', S('local.floor.fill'), None)
        o = self.pair.o
        o.R[RH], o.R[RL] = BUF >> 8, BUF & 255
        self.pair.truth.see(P['half.begin'], o.R, o.mem)

    def copy(self, inject=None):
        self.step('copy', S('local.copy.call'), inject=inject)

    def plot(self, row, col, picture, kind, rows=32, head=0, mirrored=False, inject=None):
        """The plotter as the game calls it; picture: the address of its count byte."""
        at = BUF + ROW * row + col
        self.step('plot', P['plot.mirror.entry' if mirrored else 'plot.plain.entry'], inject=inject,
                  set_=[(RB, at >> 8), (RC, at & 255), (RH, picture >> 8), (RL, picture & 255), (RIXL, rows)],
                  poke=[(P['var.kind'], kind), (P['var.head'], head & 255), (P['var.head'] + 1, head >> 8)])

    def person(self, row, col, kind, pose, mirrored=False, inject=None):
        first, step = POSES[(kind > 0) + (kind > 8)]        # not-address: types 1-8 are men
        self.plot(row, col, first + step * pose - 1, kind, 32, HEAD_OF[pose] * HEAD if kind else 0, mirrored, inject)

    def door(self, row, col, inject=None):
        at = BUF + ROW * row + col
        self.step('plot', S('local.door.near'), set_=[(RB, at >> 8), (RC, at & 255)], inject=inject)

    def colour(self, half, a):
        at = hwaddr.ATTR + 36 + 256 * half                  # not-address: the first cell of a half
        self.step('colour', P['colour.fill'], None, [(RA, a), (RH, at >> 8), (RL, at & 255), (RC, 9)])


class Enough(Exception):
    """A broken build has been caught."""


def unit_tests(patch, states, few=False):
    """-> Counter: cases by name, and '... FAIL!' with '  why' lines. few: stop at the first failure (a negative control)."""
    c = collections.Counter()

    def done(name, bench):
        if bench.why:
            c[name + ' FAIL!'] += 1
            c['  %s: %s' % (name, bench.why[0])] += 1
            bench.why = []
            if few:
                raise Enough
        else:
            c[name] += 1
    try:
        _cases(patch, states, few, done)
    except Enough:
        pass
    return c


def _things(mem):
    """Pictures of things to stand in front, by their count bytes: (address, rows): Adrian's own with a thing's number do for three
    bytes a row; two bytes a row need a picture that says so."""
    wide = POSES[0][0] - 1
    narrow = next(a for a in range(BUF + 2 * HALF * ROW + 512, S('local.table.reverse') - 200) if mem[a] == 1)       # not-address: behind buffer and stack
    return (wide, 32), (wide, 11), (narrow, 24), (narrow, 40)


def _cases(patch, states, few, done):

    rnd = random.Random(1987)                               # not-address: a seed
    thing = 60                                              # a type of a thing
    st = states[len(states) // 2]
    b = Bench(patch, st)
    if not few:
        n, bad = plot_cases(b.mem)
        if bad:
            b.why.append('what a skipped plot owes: %s' % (bad[0],))
        for t, owe in ((0, 'OWE_ADRIAN'), (5, 'OWE_GUEST')):            # not-address: a type
            if abs(skipped(False, t, 32, 0, BUF)['t'] + 20 - 26 * OWES[owe]) > 26:         # not-address: T of the four bytes, of a round
                b.why.append('what a skipped plot owes: %s' % owe)
        done('skipped plots (%d)' % n, b)
    # people before and behind each other, things and doorways between them, every place and pose
    spots = _things(b.mem)
    for k in range(4 if few else 136):                      # not-address: types x poses
        b.begin()
        t, pose = divmod(k * 37 % 136, 8)                   # not-address: types x poses
        for half in (0, HALF):
            row = half + (24, 0, 1, 23, 12)[k % 5]          # not-address: rows
            col = (2, 24, 25, 0, 11, 1, 23)[k % 7]          # not-address: columns
            b.person(row, col, t, pose, bool(k & 1) ^ bool(half))
            at, rows = spots[k % 4]
            b.plot(half + min(HALF - rows, 20 + k % 9), min(col + 1, 24), at, thing, rows, 0, bool(k & 2))          # not-address: rows
            b.person(half + 18, (col + 2) % 24, (t + 5) % 17, pose, bool(k & 4))         # not-address: places
            b.person(half + 20, (col + 1) % 24, 0, (pose + 3) % 8, not k & 1)           # not-address: places
            b.door(half + (10, 0)[k & 1], (col + 20) % 21)                              # not-address: places
        b.copy()
        done('people, things and doorways', b)
    # colours of the halves
    for a in ((0x28, 0x28), (0x20, 0x20), (0x20, 0x10), (0x38, 0x38), (0, 0), (0x30, 0x30)):         # not-address: attributes
        for half in (0, 1):
            b.colour(half, a[half])
        done('room colours', b)
        b.begin()
        b.person(20, 5, 0, 1)
        b.person(HALF + 20, 5, 0, 2, True)                  # not-address: places
        b.person(HALF + 21, 7, 3, 2, True)                  # not-address: places
        b.door(8, 6)
        b.copy()
        done('people in room colours', b)
    b.step('letters', P['letters.begin'], None, [(RA, 1)])
    done('big letters', b)
    b.step('letters', P['letters.back'], None)
    done('big letters gone', b)
    b.step('wipe', P['wipe.lower'], None)
    done('lower half cleared', b)
    b.step('wipe upper', P['wipe.upper.call'], P['wipe.upper.done'], [(RH, hwaddr.SCREEN >> 8), (RL, 36)])        # not-address: column 4
    done('upper half cleared', b)
    b.begin()
    b.person(20, 5, 0, 1)
    b.copy()
    done('back with the next copy', b)
    b.begin()
    b.copy()
    done('an empty picture', b)
    # interrupts at any place of the hooks
    for k in range(8 if few else 90):
        b.begin()
        b.person(20, 5, k % 17, k % 8, bool(k & 1), rnd.randrange(2, 2500))             # not-address: instructions
        b.plot(20, 6, *spots[k % 2][:1], thing, spots[k % 2][1], 0, bool(k & 2), rnd.randrange(2, 3500))             # not-address: instructions
        b.door(10, 4, rnd.randrange(2, 5000))               # not-address: instructions
        b.copy(rnd.randrange(3000, 8000))                   # not-address: instructions
        done('interrupt in a hook', b)
    for s in states[:2 if few else 6]:
        q = Bench(patch, s)
        for _k in range(2 if few else 8):
            q.why += q.pair.event(P['halves.first'], s[0], q.mem, inject=rnd.randrange(2, 30000))       # not-address: an instruction
            done('pass with an interrupt', q)
    # the game starts BASIC anew
    m = b.pair.b
    m.R[RPC] = S('local.game.reset')
    m.nx.nr.pop(0x51, None)                                 # not-address: NextReg of slot 1
    m.run(0, m.R[RSP], limit=2000)                          # not-address: an instruction budget
    if m.R[RPC] or m.nx.shows or not m.nx.rom_back:
        b.why.append('reset: Layer 2 on, or no ROM')
    done('reset', b)
    if few:
        return
    # speeds: the caller's own is given back, and a pass takes the original's time at it
    for speed in (1, 2, 3):
        b = Bench(patch, st, speed)
        o = w = 0
        for s in states:
            b.why += b.pair.event(P['halves.first'], s[0], [0] * hwaddr.SCREEN + list(s[1]))
            o, w = o + b.pair.o.waited, w + b.pair.b.waited * (1 << speed)
            done('speed %d' % speed, b)
        if speed < 3 and w > o * (1.02, 1.02, 1.4)[speed]:             # not-address: at 14 MHz the hooks are 1.6 times as fast as the game
            b.why.append('speed %d: %.3f of the original\'s time' % (speed, w / o))
            done('speed %d' % speed, b)
    # a board whose memory waits at 28 MHz: passes one after the other
    b = Bench(patch, st, waits=True)
    for s in states * 2:
        b.why += b.pair.event(P['halves.first'], s[0], [0] * hwaddr.SCREEN + list(s[1]))
        done('pass with memory that waits', b)
    # the options
    for name, q in (('guests in black', Patch(black=True, cmap={})), ('no outline', Patch(outline=False, cmap={}))):
        b = Bench(q, st)
        b.begin()
        b.person(20, 5, 0, 1)
        b.person(20, 9, 7, 1)
        b.copy()
        for half in (0, 1):
            b.colour(half, 0x28)                            # not-address: an attribute
        pal = b.pair.b.nx.colours
        cyan = paper_colour(5)
        want = (BLACK if q.black else BODY[7], cyan if q.black else LIGHT, cyan if q.outline else TRANS)
        if tuple(pal[ENTRY[KINDS[7], p]] for p in PARTS) != want or pal[ENTRY['adrian', 'line']] != (cyan if q.outline else TRANS):
            b.why.append('%s: other colours' % name)
        done(name, b)


OWES = {'OWE_ADRIAN': 219, 'OWE_GUEST': 231}            # rounds of 26 T, as in the hooks


def negative_patches():
    """Broken builds the checks must catch."""
    nop = lambda n: bytes(n)
    y = lambda k, v: Patch(cmap={}, poke={k: v})

    class Wrong(Patch):
        """Another art than the people's own."""

        def __init__(self, change):
            Patch.__init__(self, cmap={})
            self.change = change

        def make(self, peek):
            Patch.make(self, peek)
            self.art = [bytes(self.change.get(v, v) for v in p) for p in self.art]
            return self

    class Dark(Patch):
        def palette(self, paper):
            pal = bytearray(Patch.palette(self, paper))
            pal[ENTRY['adrian', 'line']] = BLACK
            return bytes(pal)
    one, two = ENTRY['guest_01', 'body'], ENTRY['guest_02', 'body']
    jr = b'\x18'                                            # not-address: an instruction
    return [('the pictures never change places', y('h_copy.neg_flip', nop(2))),
            ('the hidden picture is not cleared', y('h_copy.neg_clear', jr)),
            ('people stay where ink = paper', y('h_col.neg_ink', b'\x06\x00')),                  # not-address: LD B,0
            ('people stay under the big letters', y('h_let.neg_let', nop(3))),
            ('people stay in a cleared half', y('h_wipe.neg_wipe', nop(3))),
            ('two papers at once are not seen', y('h_col.neg_mix', nop(3))),
            ('the speed is not given back', y('finish.neg_speed', nop(3))),
            ('the original\'s time is not waited out', Patch(cmap={}, poke={'finish.neg_wait': b'\x18\x09', 'h_settle.neg_settle': b'\x18\x06'})),        # not-address: JR behind the loop
            ('the near doorway hides nobody', y('h_door.neg_door', nop(3))),
            ('things hide nobody', y('thing.neg_cut', nop(3))),
            ('nobody is turned round', y('h_fig.neg_turn', nop(2))),
            ('the line leaves its half', y('h_fig.neg_low', nop(1))),
            ('the plotter\'s own code is not kept up', y('h_fig.neg_sp', nop(3))),
            ('no line round the people', Wrong({ENTRY[k, 'line']: 0 for k in KINDS})),
            ('holes instead of light dots', Wrong({ENTRY[k, 'inside']: 0 for k in KINDS})),
            ('Adrian\'s line in a colour of its own', Dark(cmap={})),
            ('two guests in each other\'s colours', Wrong({one: two, two: one}))]


# ---- building ---------------------------------------------------------------------------------------------------------------
def build(z80, out, name, say=print):
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(str(out), name + '.nex')
    zt.convert(str(z80), plain, TAIL, True, quiet=True, keep_printer_buffer=True)
    bad = boot_check(plain, z80, None)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    ok, first, files = not bad, None, {}
    for suffix, what, kw in (('', 'Sprites   ', {}), ('_nooutline', 'No outline', dict(outline=False)),
                             ('_black', 'Black     ', dict(black=True))):
        p = Patch(**kw)
        f = os.path.join(str(out), name + '_sprites%s.nex' % suffix)
        zt.convert(str(z80), f, None, True, quiet=True, patch=p)
        bad = boot_check(f, z80, p)
        ok = ok and not bad
        files[suffix] = os.path.basename(f)
        first = first or p
        say('%s: %s  %s  boot %s' % (what, os.path.basename(f), md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    toggles = dict(figoutline.toggle(files['_nooutline']))
    for menu, what, f in (('Guests in black', 'all guests black like Adrian, with a line in the colour of the wall', files['_black']),
                          ('Original look', 'people and rooms in one black, as the original shows them', name + '.nex')):
        toggles[menu] = {'logic': False, 'what': what, 'default': f, 'loading': None, 'colours': {}}
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': files[''], 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return ok, first


def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: paging as in the snapshot, every register and every RAM
    byte 0x4000-0xFFFF the snapshot's own (patched places included), but for the unused bytes the tail stands in."""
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
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26],
               '7FFD': st['p7ffd'] & 0x3F}                         # not-address: port value
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1,
               '7FFD': s.port7ffd & 0x3F}                         # not-address: port value
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = bytes(hwaddr.BANK_SIZE) + bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[0])
        diffs = [a for a in range(hwaddr.SCREEN, len(ram)) if mem[a] != ram[a] and not TAIL <= a < TAIL + TAIL_ROOM]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
        if patch is not None and bytes(mem[a] for a in range(ROM_KEEPS, hwaddr.SCREEN)) != _rom()[ROM_KEEPS:]:
            bad.append((nexload, 'the ROM\'s font is not in the hooks\' page'))
    return bad


# ---- painting -----------------------------------------------------------------------------------------------------------
def colour_identity(peek):
    b = hashlib.md5()
    for k, v in sorted(pictures(peek).items()):
        b.update(repr((k, v)).encode())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'complete-bastard-bytes-1: kind:picture:line:byte', 'inputs': b.hexdigest(),
            'geometry': None}


def _built(nex):
    """A built sprite .nex -> (its banks, the unpatched game's peek)."""
    from . import recolour as rc
    have = rc.banks(nex)
    if not {5, 2, 0, PG_HOOK // 2, PG_ART // 2} <= set(have):
        raise ValueError('not a Complete Bastard sprite build')
    built = rc.nex_peek(nex)
    fix = {}
    for a, old, new in Patch(cmap={}).sites:
        if bytes(built(a + k) for k in range(3)) != new:
            raise ValueError("patch site 0x%04X does not hold this build's hook" % a)
        fix.update({a + k: b for k, b in enumerate(old)})
    return have, lambda a: fix.get(a, built(a))


# the colours a "figures" section names, 1-15: 1 = the figure's own, 2 and 3 black (inside, outline), then white, dark white, dark red, red,
# orange, yellow, green, dark green, cyan, blue, dark magenta, magenta
PAINTS = (None, BLACK, BLACK, 0xFF, 0xB6, 0xA0, 0xE0, 0xF0, 0xFC, 0x1C, 0x14, 0x1F, 0x03, 0xA2, 0xE7)                # not-address: RRRGGGBB


def dress_figures(nex, rules):
    """A paint file's "figures" section on a built sprite .nex: every kind's body, inside and outline are palette entries of its own. An
    entry that gets a colour here no longer follows the room's paper."""
    from . import figpaint, recolour as rc
    bank = bytearray(rc.banks(nex).get(PG_HOOK // 2) or b'')
    y = Patch(cmap={}).syms
    at, fol = y['pal'] - ORG, y['follow'] - ORG
    if not bank or bank[at] != TRANS or bank[at + BLACK_AT] != BLACK:
        raise ValueError('not a Complete Bastard sprite build')
    if any(':' in k for k in rules):
        raise ValueError('figures: a whole kind takes a colour here; one picture is painted byte by byte ("entries")')
    follow = list(bank[fol:bank.index(0, fol)])
    for i, k in enumerate(KINDS):
        rule = figpaint.rule_for(rules, k)
        for part, place in (('body', 'body'), ('inside', 'inside'), ('outline', 'line')):
            if part in rule:
                n, e = rule[part], ENTRY[k, place]
                bank[at + e] = (TRANS if not n and place == 'line' else BLACK if not n else BODY[i] if n == 1 else PAINTS[n - 1])
                follow = [f for f in follow if f != e]
    bank[fol:fol + len(follow) + 1] = bytes(follow) + b'\0'
    return rc.splice(nex, {PG_HOOK // 2: bytes(bank)})[0]


def recolour(nex, cmap):
    """Built sprite .nex bytes + colour map -> (new .nex bytes, info). Only the pictures change."""
    from .recolour import splice
    have, peek = _built(nex)
    q = Patch(cmap={}).make(peek)
    if q.artbanks()[PG_ART // 2] != bytes(have[PG_ART // 2]) and not cmap:
        raise ValueError("the pictures differ from this version's (rebuild with nexclash.py auto)")
    out, changed = splice(nex, Patch(cmap=cmap).make(peek).artbanks())
    used = sum(1 for k in cmap if k.count(':') == 3)
    return out, {'banks changed': changed, 'map entries used': used, 'map entries ignored': len(cmap) - used}


# ---- auto ---------------------------------------------------------------------------------------------------------------
NEG_FRAMES = 1500                               # not-address: frames of a negative control's replay: the first passes
STATE_FRAMES = 6000                             # not-address: a short run takes its states from here
VIS_METHOD = 'the original\'s order and masks'
VIS_ZERO = 'every dot of every shown picture is compared with its person\'s own colour'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (people on two Layer 2 pictures, in the game\'s own drawing order)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s; light dots bright white, Adrian\'s in the colour of the wall, like the line round everybody' % ', '.join(
        '%s %s' % (k.replace('_', ' '), NAMES[c]) for k, c in zip(KINDS, BODY)))
    seen = spritecheck.Passes()
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        patch = Patch(cmap={})                              # the people's own colours: what the original's pictures give
        c, ex, states, pair = verify(patch, r, stop=quick, collect=8, seen=seen)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if len(states) < 8:                                 # not-address: a short run: its unit cases need passes of the game
            states = verify(Patch(cmap={}), r, stop=STATE_FRAMES, collect=8)[2]
        if not quick and not c['figure dots compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        caught = {}
        for nm, q in negative_patches():
            caught[nm] = any(k.endswith('FAIL!') for k in unit_tests(q, states, few=True))
            if not caught[nm]:
                caught[nm] = any(k.endswith('!') for k in verify(q, r, stop=NEG_FRAMES)[0])
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(caught) - len(missed), len(caught)))
        for k in sorted(u):
            if k.startswith('  ') and ':' in k:
                say('           %s' % k[:240])
        cells = c['visible colour cells checked'] or (quick and u['people, things and doorways'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, cells, 0, 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original 0 (%s)' % (VIS_METHOD, cells, VIS_ZERO))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d people, %d things, %d doorways, %d figure dots -> %s' % (
            os.path.basename(str(r)), c['frames'], c['pass events'], c['people'], c['things'], c['doorways'],
            c['figure dots compared'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        if pair:
            for k, (o, b, n) in sorted(pair.t.items()):
                say('            time of a %s: %.4f of the original (%d of them)' % (k, o / b if b else 0, n))
            say('            a pass up to its wait: %.4f to %.4f of the original\'s length; the longest delay %d T' % (*pair.worst, pair.slowest))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'pass events', 'people', 'things', 'doorways', 'figure dots compared'):
                say('            %s: %d' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    if a.rzx:
        say('Sprites   : %s' % spritecheck.report(runchecks.RUN, seen))
        ok = ok and runchecks.RUN[-1]['status'] != 'fail'
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
