"""Through the Trap Door (Piranha, 1987, 48K) - engine 'through_the_trap_door': the figures on Layer 2 over the clean
scenery. Facts and decisions: games/through_the_trap_door.md; hooks: asm/through_the_trap_door_hooks.asm.

The game composes a map of 32 x 22 cells (tile set, tile, colour) from its objects, back to front, and draws the cells that
differ from the last map into its own screen. All of that runs on unchanged, in bank 5, which is no longer shown. The
machine shows bank 7, the scenery alone, with the figures on a double Layer 2 picture over it, both changed together off
the video beam. Which black pixels belong to a figure (closed inside it, and a line of 1 pixel round it) is worked out at
build time from the game's own pictures: every picture the composer can be given is walked through its commands
(`walk`), filled from outside (`picture_mask`), and the masks are found at run time by picture place and tile.
The verify runs the patched code from the map clear to the map copy at every pass beside the original's: the game's
memory and registers must be the same, and bank 7 and Layer 2 those of a model made from the original's own cells.
"""
import collections
import copy
import itertools
import os

import numpy as np

from . import enginekit, hooklib, hwaddr, scenerypaint, sitetable

NAME = 'through_the_trap_door'
T = sitetable.load(NAME)
S = T.site
CODE_PAGE, DATA_PAGE, CUR_PAGE, PREV_PAGE, COL_PAGE, BERK_PAGE, CUT_PAGE, IDX_PAGE, MASK_PAGE, PTR_PAGE = 24, 25, 26, 27, 29, 30, 31, 32, 36, 38
L2_BANKS = (20, 23)
PAGE = 0x2000                      # not-address: an 8K page
FONT = 0x3D00                      # not-address: the ROM's character set, kept in the hook page (0xBA6C reads it)
ROWS, COLS = 22, 32
CELLS = ROWS * COLS
TRANS, MARK = 0xE3, 0xFE
PTRS_AT = 0x100                    # not-address: offset in PTR_PAGE (PTRS in the hook source)
L2COL = (0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)      # the eight bright colours; magenta never the clear 0xE3
PLAYER_INK, DARK_WHITE = 1, 0xB6
SITES = {   # address: (bytes replaced, opcode, hook)
    S('local.clear.call'): (3, 0xCD, 'h_clear'), S('local.copy.call'): (3, 0xCD, 'h_pass'),
    S('local.scan'): (3, 0xC3, 'h_scan'), S('local.cell.take'): (3, 0xC3, 'h_take'),
    S('local.cell.put'): (3, 0xC3, 'h_put'), S('local.colours.run'): (3, 0xCD, 'h_bank5'),
    S('local.colours.fill'): (3, 0xCD, 'h_bank5'), S('local.panel.cell'): (3, 0xCD, 'h_panel'),
    S('local.char.end'): (3, 0xC3, 'h_char'), S('local.room.end'): (3, 0xC3, 'h_room'),
}
SITE_NAMES = {S(n): n for n in ('local.clear.call', 'local.copy.call', 'local.scan', 'local.cell.take', 'local.cell.put',
                                'local.colours.run', 'local.colours.fill', 'local.panel.cell', 'local.char.end', 'local.room.end')}
INTERIORS = {a + k: a for a in SITES for k in (1, 2)}
scenery_map = scenerypaint.ula_map


def is_through_the_trap_door(snap):
    return T.accepts(snap)


def load_profile():
    return enginekit.load_profile(NAME)


# ---- the picture language (0xB3B3, its commands from 0xEC up) --------------------------------------------------------
def walk(mem, start, tset, choose, limit=3000):
    """One way through a picture. mem: the 64K memory; choose(kind, address, count) -> which branch.
    -> [(row, column, place, tile, colour byte, own paper, tile set)], in drawing order, from the picture's origin."""
    out, ix, y, x, oy, ox, dcol, calls, over = [], start, 0, 0, 0, 0, 0, [], {}
    n1 = n2 = p1 = p2 = 0

    def g(a):
        return over.get(a, mem[a & 0xFFFF])

    def word(a):
        return g(a) | g(a + 1) << 8
    for _ in range(limit):
        t = g(ix)
        if t < 0xEC:
            if dcol:
                raw = dcol
            else:
                ix += 1
                raw = g(ix)
            step = g(ix + 1)
            out.append((y, x, ix, t, raw, bool(raw & 56), tset))
            if step != 0xFF:
                step &= 127
                x = (x + step - 32 + 128) % 256 - 128
                y += step < 33
                ix += 2
                continue
        ix += 1
        if t < 0xEC or t == 0xFF:                      # the end: back to the caller, at the origin
            dcol, y, x = 0, oy, ox
            if not calls:
                return out
            ix = calls.pop()
        elif t == 0xEC:                                # one of n tiles at random
            n = g(ix)
            v = g(ix + 1 + choose('tile', ix, n))
            ix += n + 1
            over[ix] = v
        elif t == 0xED:                                # a sound
            ix += 1
        elif t in (0xEE, 0xF0):                        # repeat, two levels
            if t == 0xEE:
                n1, p1 = g(ix), ix + 1
            else:
                n2, p2 = g(ix), ix + 1
            ix += 1
        elif t == 0xEF:
            n1 = (n1 - 1) & 255
            ix = p1 if n1 else ix
        elif t == 0xF1:
            n2 = (n2 - 1) & 255
            ix = p2 if n2 else ix
        elif t == 0xF2:                                # one colour for all that follows
            dcol = g(ix)
            ix += 1
        elif t == 0xF4:                                # tile set
            tset = g(ix)
            ix += 1
        elif t == 0xF3:                                # one of n pictures in turn
            ix = word(ix + 2 + 2 * choose('turn', ix, g(ix + 1)))
        elif t == 0xF7:                                # ... at random
            ix = word(ix + 1 + 2 * choose('random', ix, g(ix)))
        elif t == 0xFD:                                # ... by a variable of the game (0-2 in play)
            ix = word(ix + 2 * choose('state', ix, 3))
        elif t in (0xF5, 0xF6):                        # now and then one of n tiles / colours
            n = g(ix + 2)
            v = g(ix + 3 + choose('tile', ix, n))
            ix += 3 + n
            over[ix + (t == 0xF6)] = v
        elif t == 0xF8:                                # go to
            ix = word(ix)
        elif t == 0xF9:                                # one of n pictures for a time
            ix = word(ix + 4 + 4 * choose('time', ix, g(ix)))
        elif t in (0xFA, 0xFE):                        # move (0xFE: the origin too)
            y = (y + g(ix) + 128) % 256 - 128
            x = (x + g(ix + 1) + 128) % 256 - 128
            ix += 2
            if t == 0xFE:
                oy, ox = y, x
        elif t == 0xFB:                                # a picture inside this one
            calls.append(ix + 2)
            ix = word(ix)
        elif t == 0xFC:                                # go to, or on
            ix = word(ix) if choose('go', ix, 2) == 0 else ix + 2
    raise ValueError('picture %04X has no end' % start)


def variants(mem, start, tset, most=200):
    """Every branch of a picture alone, and all of them together while they are at most `most` pictures."""
    points, seen, done, todo = {}, [], set(), [{}]

    def run(pick):
        def choose(kind, a, n):
            points.setdefault(a, max(1, n))
            return min(pick.get(a, 0), max(1, n) - 1)
        return walk(mem, start, tset, choose)
    while todo and len(seen) < 4 * most:
        pick = todo.pop(0)
        key = tuple(sorted(pick.items()))
        if key in done:
            continue
        done.add(key)
        before = set(points)
        seen.append(run(pick))
        for a in sorted(set(points) - before if pick else points):
            todo += [{**pick, a: i} for i in range(1, points[a])]
    total = 1
    for n in points.values():
        total *= n
    if 1 < total <= most:
        for c in itertools.product(*[range(n) for n in points.values()]):
            pick = {a: i for a, i in zip(points, c) if i}
            if tuple(sorted(pick.items())) not in done:
                seen.append(run(pick))
    return seen


def tile_bytes(mem, tset, tile, raw):
    p = S('local.tiles.sets') + 2 * tset
    p = (mem[p] | mem[p + 1] << 8) + 8 * tile
    b = [mem[(p + i) & 0xFFFF] for i in range(8)]
    return [int('{:08b}'.format(v)[::-1], 2) for v in b] if raw & 128 else b


def bits(rows):
    return np.unpackbits(np.array(list(rows), np.uint8)[:, None], axis=1).astype(bool)


def _grow(m):
    o = m.copy()
    o[1:] |= m[:-1]
    o[:-1] |= m[1:]
    o[:, 1:] |= m[:, :-1]
    o[:, :-1] |= m[:, 1:]
    return o


def picture_mask(mem, cells, outline):
    """The black that belongs to a picture: its pixels no way leads to from outside without crossing ink, and with
    `outline` the ring of 1 pixel round it. -> {(place, tile): 8 bytes}, inside its own cells only."""
    top = {(c[0], c[1]): c for c in cells}
    y0, x0 = min(y for y, _ in top) - 1, min(x for _, x in top) - 1
    h, w = max(y for y, _ in top) - y0 + 2, max(x for _, x in top) - x0 + 2
    ink = np.zeros((h * 8, w * 8), bool)
    at = {}
    for (y, x), (_, _, place, tile, raw, own, tset) in top.items():
        at[y, x] = r = (slice((y - y0) * 8, (y - y0) * 8 + 8), slice((x - x0) * 8, (x - x0) * 8 + 8))
        ink[r] = True if own else bits(tile_bytes(mem, tset, tile, raw))
    free = ~ink
    out = np.zeros_like(ink)
    out[0] = out[-1] = True
    out[:, 0] = out[:, -1] = True
    while True:
        n = _grow(out) & free | out
        if (n == out).all():
            break
        out = n
    body = ~out
    black = body & ~ink
    if outline:
        black |= _grow(body) & ~body
    return {(c[2], c[3]): np.packbits(black[at[k]], axis=1).tobytes() for k, c in top.items()}


def masks(mem, outline=True):
    """{(figure, place, tile): 8 bytes} for every picture of the profile. A place that has another mask in another pose (an
    arm, a neighbour's line) keeps what all of them share: the rest is a gap in one of the poses."""
    out, seen = {}, set()
    for start, tset, fig in load_profile()['pictures']:
        for cells in variants(mem, start, tset):
            key = (fig, tuple(cells))
            if not cells or key in seen:
                continue
            seen.add(key)
            for (place, tile), m in picture_mask(mem, cells, bool(fig) and outline).items():
                k = (fig, place, tile)
                out[k] = bytes(a & b for a, b in zip(out[k], m)) if k in out else m
    return out


def mask_pages(found):
    """masks() -> (4 index pages, 2 mask pages). Index page = bits 10-11 of the place, bucket = bits 0-9 (2-byte address, 0 none);
    entry: place high byte (bit 7 clear = scenery), tile, mask address (bit 14 set: the second mask page), next entry."""
    base = 0xA000                                      # not-address: slot 5, where the hook maps them
    where, store = {}, bytearray()
    for m in sorted(set(found.values())):
        if len(store) % PAGE + 8 > PAGE:
            store += bytes(-len(store) % PAGE)
        n = len(store)
        store += m
        where[m] = base + n % PAGE | (0x4000 if n >= PAGE else 0)
    if len(store) > 2 * PAGE:
        raise ValueError('%d bytes of masks' % len(store))
    pages = [bytearray(PAGE) for _ in range(4)]
    free = [0x800] * 4
    for (fig, place, tile), m in sorted(found.items(), reverse=True):
        if place < 0x8000:
            raise ValueError('a picture below 0x8000')
        k = place >> 10 & 3
        pg, b, e = pages[k], (place & 0x3FF) * 2, free[k]
        if e + 6 > PAGE:
            raise ValueError('index page %d is full' % k)
        free[k] += 6
        pg[e:e + 6] = bytes((place >> 8 if fig else place >> 8 & 0x7F, tile)) + where[m].to_bytes(2, 'little') + pg[b:b + 2]
        pg[b:b + 2] = (base + e).to_bytes(2, 'little')
    return pages, [bytes(store[:PAGE].ljust(PAGE, b'\0')), bytes(store[PAGE:].ljust(PAGE, b'\0'))]


def colour_page(colours):
    """8 colours x 256 (ink nibble, black nibble) x 4 pixels."""
    pg = bytearray()
    for c in colours:
        for v in range(256):
            pg += bytes(c if v >> 4 & 8 >> i else 0 if v & 8 >> i else TRANS for i in range(4))
    return bytes(pg)


def cut_page():
    one = bytearray()
    for v in range(256):
        one += bytes(TRANS if (v >> 4 | v) & 8 >> i else MARK for i in range(4))
    return bytes(one) * 8


class Patch:
    uses_printer_buffer = False
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory
    ram_slot1_after_alt = True

    def __init__(self, outline=True, white=False):
        from .build import rom48
        self.name = 'Through the Trap Door: the figures on Layer 2 over the clean scenery'
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.outline, self.white = outline, white
        self.player = DARK_WHITE if white else L2COL[PLAYER_INK]
        self.stub_extra = bytes.fromhex(h['setup'])
        self.page = bytearray.fromhex(h['page'])
        self.page[self.syms['v_player'] - PAGE] = self.player
        self.page[FONT - PAGE:] = rom48()[FONT:2 * PAGE]
        self.slot1 = (CODE_PAGE, self.syms['regblock'])
        self.altrom = (PAGE, FONT)
        self.extra_banks = {}
        self.sites = [(a, bytes.fromhex(''.join('%02x' % b for b in T.expected(SITE_NAMES[a])[:n])),
                       bytes((op,)) + self.syms[hook].to_bytes(2, 'little')) for a, (n, op, hook) in SITES.items()]

    def pages(self, mem):
        """The build's own pages, made from the game's memory: {page: 8K}."""
        data = bytearray(PAGE)
        for c in range(CELLS):
            data[PTRS_AT + 3 * c:PTRS_AT + 3 * c + 2] = (0xC000 + 8 * c).to_bytes(2, 'little')
        colours = list(L2COL)
        berk = colours[:]
        berk[PLAYER_INK] = self.player
        idx, msk = mask_pages(masks(mem, self.outline))
        out = {CODE_PAGE: bytes(self.page), DATA_PAGE: bytes(PAGE), PTR_PAGE: bytes(data), PTR_PAGE + 1: bytes(PAGE), CUR_PAGE: bytes(PAGE), PREV_PAGE: bytes(PAGE),
               PREV_PAGE + 1: bytes(PAGE), COL_PAGE: colour_page(colours), BERK_PAGE: colour_page(berk), CUT_PAGE: cut_page()}
        out.update({IDX_PAGE + i: bytes(p) for i, p in enumerate(idx)})
        out.update({MASK_PAGE + i: p for i, p in enumerate(msk)})
        return out

    def apply(self, snap):
        if not is_through_the_trap_door(snap):
            raise ValueError('Not the supported Through the Trap Door snapshot')
        from .build import rom48
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        pages = self.pages(rom48() + bytes(ram))
        self.extra_banks = {b: pages[2 * b] + pages[2 * b + 1] for b in range(CODE_PAGE // 2, PTR_PAGE // 2 + 1)}
        base, n = hwaddr.SCREEN, hwaddr.BANK_SIZE
        for a, old, new in self.sites:
            if bytes(ram[a - base:a - base + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
            ram[a - base:a - base + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])


def build(source, destination, **kw):
    from . import z80tonex as zt
    p = Patch(**kw)
    zt.convert(str(source), str(destination), patch=p, quiet=True)
    return p


# ---- the machine a hook runs on ------------------------------------------------------------------------------------
CMP = tuple(hooklib.CMP)           # all but R, T, MEMPTR: the game never reads R (survey of the whole recording)
FAST = 6.5                         # 28 MHz's real factor with the read wait states (hooklib.NextModel)
FRAME_T, LINE_T, NLINES, INT_LINE = 69888, 224, 312, 248       # not-address: 48K timing
BEAM_OK = (192, 300)               # video lines a change of picture may start on
DEAD = 64                          # stack bytes below SP a hook may leave different (its own calls and pushes)
PASS_FROM, PASS_TO = S('local.clear.call'), S('local.map.copy')
GAME_PAGES = (10, 11, 4, 5, 0, 1)
MAPS = (S('local.map.a'), S('local.map.b'))
CELL_SITES = (S('local.cell.take'), S('local.cell.put'))
MAP_BYTES = 3 * CELLS


class Next:
    """The Next's memory and registers between hooks: 8K pages, MMU, 7FFD, Layer 2's port. The game's own six pages are
    copied in from the original's memory before every run."""
    def __init__(self, patch, mem):
        from .build import rom48
        self.patch, self.rom = patch, rom48()
        self.alt = bytearray(self.rom)
        lo, hi = patch.altrom
        self.alt[lo:hi] = patch.page[lo - PAGE:hi - PAGE]
        self.pages = {k: bytearray(v) for k, v in patch.pages(mem).items()}
        for b in L2_BANKS:
            for k in range(6):
                self.pages[2 * b + k] = bytearray([TRANS]) * PAGE
        for p in (14, 15) + GAME_PAGES:
            self.pages[p] = bytearray(PAGE)
        self.pages[14][:6912] = mem[hwaddr.SCREEN:hwaddr.SCREEN + 6912]
        self.nr = {7: 0, 8: 0, 0x12: L2_BANKS[1]}
        self.mmu = [255, CODE_PAGE, 10, 11, 4, 5, 0, 1]
        self.p7ffd, self.l2, self.sel = 0x30, 0, 0
        self.clock = 0.0                 # real T at 3.5 MHz since the first interrupt line
        self.bad, self.outs, self.beam = [], [], []
        self.psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}

    def v(self, sym, n=1):
        a = self.patch.syms[sym] - PAGE
        return int.from_bytes(self.pages[CODE_PAGE][a:a + n], 'little')

    def line(self):
        return (int(self.clock) // LINE_T + INT_LINE) % NLINES

    def load(self, mem):
        for i, p in enumerate(GAME_PAGES):
            self.pages[p][:] = mem[0x4000 + i * PAGE:0x4000 + (i + 1) * PAGE]
        for a, v in self.psite.items():
            self.pages[GAME_PAGES[(a >> 13) - 2]][a & 0x1FFF] = v

    def game(self):
        return b''.join(bytes(self.pages[p]) for p in GAME_PAGES)

    def shadow(self):
        return bytes(self.pages[14][:6912])

    def layer(self):
        b = self.nr[0x12]
        return np.frombuffer(b''.join(bytes(self.pages[2 * b + k]) for k in range(6)), np.uint8).reshape(192, 256)

    def nextreg(self, reg, val):
        if reg == 0x12 or 0x50 <= reg <= 0x57 and reg in (0x50, 0x52, 0x54):
            if reg == 0x12:
                self.beam.append(('picture', self.line()))
            else:
                self.bad.append('slot %d remapped (the ROM, the system variables, the stack)' % (reg - 0x50))
        self.nr[reg] = val
        if 0x50 <= reg <= 0x57:
            self.mmu[reg - 0x50] = val

    def read_port(self, regs, port):
        if port == hwaddr.PORT_NEXT_REG_DATA:
            if self.sel in (0x1E, 0x1F):
                n = self.line()
                return n >> 8 if self.sel == 0x1E else n & 255
            return self.nr.get(self.sel, 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = value
        elif port == hwaddr.PORT_NEXT_REG_DATA:
            self.nextreg(self.sel, value)
            if self.sel == 8 and value & 0x80:
                self.p7ffd &= ~0x20
        elif port == hwaddr.PORT_LAYER2:
            self.l2 = value
        elif port == 0x7FFD:                 # not-address: the 128K paging port
            if self.p7ffd & 0x20:
                self.bad.append('7FFD written while locked')
            self.p7ffd = value
            self.mmu[0:2], self.mmu[6:8] = [255, 255], [2 * (value & 7), 2 * (value & 7) + 1]
        else:
            self.outs.append((port & 255, value))


class _NMem(list):
    """The patched machine's 64K view through the MMU."""
    def __init__(self, nx):
        list.__init__(self)
        self.nx = nx

    def __len__(self):
        return 65536

    def __getitem__(self, a):
        nx = self.nx
        m = nx.mmu[a >> 13]
        return nx.alt[a] if m == 255 else nx.pages[m][a & 0x1FFF]

    def __setitem__(self, a, v):
        nx = self.nx
        m = nx.mmu[a >> 13]
        if m == 255:
            if nx.nr[7] and a >= 2 * 3 * COLS:       # below: rows 22 and 23, the game's own way past its map's end
                nx.bad.append('hook wrote the ROM at %04X' % a)
            return
        if m == 14 and a & 0x1FFF < 0x1AC0 and nx.nr[7]:
            nx.beam.append(('scenery', nx.line()))
        nx.pages[m][a & 0x1FFF] = v


def _run_next(nx, regs, stop, sp=None, limit=3000000):
    """Run the patched machine from regs to pc `stop` (and SP `sp`). -> its registers, None when it never arrives."""
    from .sk import rw_simulator
    from .z80n import install
    sim = rw_simulator()(_NMem(nx), {})
    sim.registers[:] = regs
    install(sim, nx.nextreg)
    sim.set_tracer(nx)
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    for n in range(limit):
        if n and R[24] == stop and (sp is None or R[12] == sp):
            return R
        t = R[25]
        fast = nx.nr[7] & 3
        ops[mem[R[24]]]()
        nx.clock += (R[25] - t) / FAST if fast else R[25] - t
    return None


def _run_game(mem, regs, stop, sp=None, limit=1000000, watch=None):
    """The original from regs over a copy of its memory. -> (registers, memory, writes to ports)."""
    from skoolkit.simulator import Simulator
    outs = []

    class Ports:
        def read_port(self, r, port):
            return 0xFF

        def write_port(self, r, port, value, *x):
            outs.append((port & 255, value))
    sim = Simulator(list(mem), {})
    sim.registers[:] = regs
    sim.set_tracer(Ports())
    R, ops, m = sim.registers, sim.opcodes, sim.memory
    for n in range(limit):
        pc = R[24]
        if n and pc == stop and (sp is None or R[12] == sp):
            return R, m, outs
        if watch is not None and pc in CELL_SITES:
            watch.cell(pc, R, m)
        elif watch is not None and pc == S('local.object.draw'):
            watch.object(R, m)
        ops[m[pc]]()
    return None, m, outs


# ---- the model: what a pass must show, from the original's own cells -----------------------------------------------
class Model:
    """Collects the cells the original composes in a pass; picture() -> (scenery: attribute and bytes, Layer 2)."""
    def __init__(self, mem, mask, player):
        self.mask, self.player = mask, player
        self.tiles = {}
        self.mem0 = mem
        self.missing = collections.Counter()
        self.start(0)

    def start(self, base):
        self.base, self.ev, self.kind, self.taken = base, [], (0, 0), False

    def object(self, R, m):
        rec = R[8] * 256 + R[9]
        n = R[21]                                      # E': the record's length
        fig = n == 13 and bool(m[(rec + 10) & 0xFFFF] & 128)
        self.kind = (int(fig), int(fig and m[(rec + 8) & 0xFFFF] == 0x1F))

    def cell(self, pc, R, m):
        de = R[4] * 256 + R[5]
        off = (de - 2 - self.base) & 0xFFFF
        take = pc == CELL_SITES[0]
        if self.taken and not take:                    # the second site, reached through the first
            self.taken = False
            return
        self.taken = take
        raw = R[2] | R[3] if take else R[0]
        if off < MAP_BYTES and self.base:
            self.ev.append((off // 3, self.kind, R[8] * 256 + R[9], m[(de - 2) & 0xFFFF], m[(de - 1) & 0xFFFF], raw, take))

    def ink(self, tset, tile, raw):
        k = (tset, tile, raw & 128)
        if k not in self.tiles:
            self.tiles[k] = bits(tile_bytes(self.mem0, tset, tile, raw))
        return self.tiles[k]

    def black(self, fig, place, tile):
        m = self.mask.get((fig, place, tile))
        if m is None:
            self.missing[fig, place, tile] += 1
            return np.ones((8, 8), bool)
        return bits(m)

    def picture(self, outside):
        """-> ({cell: (attribute, bitmap 8 x 8 or None)} of the 704 scenery cells, Layer 2 as 176 x 256 colours)"""
        sc, l2 = {}, np.full((ROWS * 8, 256), TRANS, np.uint8)
        figs = set()
        for c, (fig, berk), place, tset, tile, raw, take in self.ev:
            r = (slice(c // COLS * 8, c // COLS * 8 + 8), slice(c % COLS * 8, c % COLS * 8 + 8))
            ink, z, paper = self.ink(tset, tile, raw), l2[r], raw >> 3 & 7
            own = paper and not take
            if fig:
                figs.add(c)
                col = lambda i: self.player if berk and i == PLAYER_INK else L2COL[i]
                if own:
                    z[...] = col(paper)
                else:
                    z[self.black(1, place, tile)] = 0
                z[ink] = col(raw & 7)
                continue
            if c in figs:                                    # scenery in front of a figure
                if own:
                    z[...] = TRANS
                else:
                    z[ink | self.black(0, place, tile)] = TRANS
            if take:
                low = sc.get(c, (0, None))[0]
                raw = raw & 0xC7 | (low << 3 if low & 64 else low) & 56
            sc[c] = (raw, ink)
        out = {}
        for c in range(CELLS):
            raw, ink = sc.get(c, (0, None))
            out[c] = (18, None) if c in outside else (raw & 0x7F | 0x40, ink)
        return out, l2


def shown_cells(scr):
    """A 6912-byte screen -> (attributes 24 x 32, pixels 192 x 256)."""
    b = np.frombuffer(scr[:6144], np.uint8)
    rows = np.array([(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(192)])
    px = np.unpackbits(b[(rows[:, None] + np.arange(32)[None])], axis=1).astype(bool)
    return np.frombuffer(scr[6144:6912], np.uint8).reshape(24, 32), px


# ---- the comparison, at every site of a running original --------------------------------------------------------------
KINDS = {S('local.colours.run'): 'colours', S('local.colours.fill'): 'colours', S('local.room.end'): 'room',
         S('local.panel.cell'): 'panel', S('local.char.end'): 'character'}
ENDS = {S('local.colours.run'): S('local.colours.run') + 3, S('local.colours.fill'): S('local.colours.fill') + 3,
        S('local.panel.cell'): S('local.panel.cell') + 3}     # room.end and char.end: at their RET


class Check:
    """before(pc) at every instruction of the original (a replay or a free run) does the same step on the build and
    compares: registers, the game's memory, ports; after a pass the scenery (bank 7) and the figures (Layer 2) with Model."""
    def __init__(self, patch, get64, regs, collect=0, every=1):
        self.patch, self.get64, self.R = patch, get64, regs
        mem = get64()
        self.nx = Next(patch, mem)
        self.model = Model(mem, masks(mem, patch.outline), patch.player)
        self.c, self.ex, self.states = collections.Counter(), collections.defaultdict(list), []
        self.collect, self.every, self.frame = collect, every, 0
        self.real = 0.0

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 4:
            self.ex[k].append((self.frame,) + tuple(info))

    def before(self, pc):
        if pc == PASS_FROM or pc in KINDS:
            self.step(pc)

    def step(self, pc):
        c, nx = self.c, self.nx
        kind = 'pass' if pc == PASS_FROM else KINDS[pc]
        c[kind] += 1
        if c[kind] % self.every and kind == 'pass':
            pass
        mem, R = self.get64(), list(self.R)
        if self.collect and sum(1 for s in self.states if s[0] == pc) < self.collect and c[kind] % 7 == 1:
            self.states.append((pc, R, mem, copy.deepcopy(nx)))
        if kind == 'pass':
            stop, sp = PASS_TO, R[12] - 2
            self.model.start(mem[S('local.var.map')] | mem[S('local.var.map') + 1] << 8)
            o, om, outs = _run_game(mem, R, stop, sp, watch=self.model)
        else:
            stop, sp = ENDS.get(pc), R[12]
            if stop is None:                            # up to the routine's own RET
                sp = R[12] + (4 if kind == 'room' else 2)
                stop = mem[sp - 2] | mem[sp - 1] << 8
            o, om, outs = _run_game(mem, R, stop, sp)
        nx.load(mem)
        nx.beam, nx.outs, t0 = [], [], nx.clock
        speed, panel = nx.nr[7], None
        try:
            p = _run_next(nx, R, stop, sp)
        except Exception as x:                          # a broken build running away (a negative control)
            self.fail('hook crashed', (kind, str(x)[:80]))
            return False
        if o is None or p is None:
            self.fail('%s: the end not reached' % kind, (o is None, p is None))
            return False
        used = nx.clock - t0
        self.real += used - (o[25] - R[25])
        c['original T, ' + kind] += o[25] - R[25]
        c['build T, ' + kind] += int(used)
        bad = [i for i in CMP if o[i] != p[i]]
        if bad:
            self.fail('%s: registers' % kind, [(i, o[i], p[i]) for i in bad[:4]])
        got, want = nx.game(), bytearray(om[0x4000:])
        for a, v in nx.psite.items():
            want[a - 0x4000] = v
        if got != bytes(want):
            d = [a + 0x4000 for a in range(0xC000) if got[a] != want[a] and not o[12] - DEAD <= a + 0x4000 < o[12]]
            if d:
                self.fail('%s: game memory' % kind, (len(d), ['%04X' % a for a in d[:4]]))
        if nx.outs != outs:
            self.fail('%s: ports' % kind, (outs[:3], nx.outs[:3]))
        if nx.nr[7] != speed:
            self.fail('speed not given back', (kind, nx.nr[7]))
        if nx.mmu != [255, CODE_PAGE, 10, 11, 4, 5, 0, 1]:
            self.fail('memory map not given back', (kind, nx.mmu[:]))
        for b in nx.bad:
            self.fail('hook: ' + b)
        nx.bad = []
        if kind == 'pass':
            self.look(om)
        elif kind == 'colours' and (nx.p7ffd & 8 or nx.l2 & 2):
            self.fail('the game\'s own screen not shown while it colours all of it')
        own, sh = bytes(want[:6912]), nx.shadow()
        if nx.p7ffd & 8 and (own[0x1000 + 0xC0:0x1100] != sh[0x1000 + 0xC0:0x1100] or own[0x1AC0:] != sh[0x1AC0:]):
            self.fail('panel differs', (kind,))
        return True

    def look(self, om):
        c, nx = self.c, self.nx
        out = {i for i in range(CELLS) if om[MAPS[0] + 3 * i] == 255}
        want, l2 = self.model.picture(out)
        for q in self.model.missing:
            self.fail('a picture place with no mask', (q[0], '%04X' % q[1], q[2]))
        self.model.missing.clear()
        attr, px = shown_cells(nx.shadow())
        c['passes compared'] += 1
        c['figure pixels compared'] += int((l2 != TRANS).sum())
        if not nx.p7ffd & 8 or not nx.l2 & 2:
            self.fail('bank 7 and Layer 2 not shown after a pass')
        bad = []
        for i, (a, b) in want.items():
            y, x = divmod(i, COLS)
            if attr[y, x] != a or b is not None and (px[y * 8:y * 8 + 8, x * 8:x * 8 + 8] != b).any():
                bad.append((y, x, int(attr[y, x]), a))
        c['visible: cells checked'] += CELLS
        c['visible: cells with a figure colour (build)'] += len(bad)
        figs = {e[0] for e in self.model.ev if e[1][0]}
        c['visible: cells with a figure colour (original)'] += sum(1 for i in figs if (om[self.model.base + 3 * i + 2] & 0x3F) != (want[i][0] & 0x3F))
        if bad:
            self.fail('scenery differs from the model', (len(bad), bad[:4]))
        got = nx.layer()
        if (got[:ROWS * 8] != l2).any() or (got[ROWS * 8:] != TRANS).any():
            ys, xs = np.nonzero(got[:ROWS * 8] != l2)
            self.fail('figures differ from the model', (len(ys), sorted({(int(y) // 8, int(x) // 8) for y, x in zip(ys, xs)})[:6]))
        for what, line in nx.beam[:1]:
            c['changes of picture'] += 1
            if not BEAM_OK[0] <= line <= BEAM_OK[1] + 2:
                self.fail('a change of picture starts in the beam', (what, line))
        c['cells a pass, most'] = max(c['cells a pass, most'], len(self.model.ev))
        c['debt lines, most'] = max(c['debt lines, most'], nx.v('v_debt', 2))
        if nx.v('v_lp', 2) < nx.patch.syms['list_low'] + 16:
            self.fail('the cell list is full', (len(self.model.ev),))


def free_run(patch, mem, regs, passes, collect=0, keys=None):
    """The original run on from a state for so many passes with no key (or keys(port) -> byte), everything compared."""
    from skoolkit.simulator import Simulator
    sim = Simulator(list(mem), {})
    sim.registers[:] = regs

    class Ports:
        def read_port(self, r, port):
            return keys(port) if keys else 0xFF

        def write_port(self, r, port, value, *x):
            pass
    sim.set_tracer(Ports())
    R, m, ops = sim.registers, sim.memory, sim.opcodes
    k = Check(patch, lambda: bytes(m), R, collect)
    while k.c['pass'] < passes and R[25] - regs[25] < passes * 40 * FRAME_T:
        k.frame = (R[25] - regs[25]) // FRAME_T
        k.nx.clock = max(k.nx.clock, 0) if R[25] == regs[25] else R[25] + k.real
        k.before(R[24])
        ops[m[R[24]]]()
    return k
