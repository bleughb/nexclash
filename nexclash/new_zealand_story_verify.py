"""The New Zealand Story: the proof by replay, run by `auto` when the start states are beside the snapshot.

There is no recording of this game. The proof plays the original and each finished .nex side by side from the same start
states (17 snapshots of play: worlds 1-5 and the six boss levels) with the same made-up key presses, frame by frame, on a
Next modelled around SkoolKit's simulator. The build's pages come from the .nex itself; what it must show comes from the
tapes' maps and the colour rules (new_zealand_story_paint.py), never from the build.

At every screen copy of the game (its return, 0xA3A3), in every kind of run:
  STATE    banks 0-6 (hook sites masked) and every register but R equal the original's (dead stack below SP masked).
Plain runs, from the second copy on:
  TILES    the 576 tiles of the play area (definition, attribute, palette) = the level map at the game's scroll;
  SPRITES  the sprite layer, drawn from the modelled sprite RAM, = the figures the original plotted for that copy.
Smooth scrolling runs, after every interrupt: the tilemap offset = a model of its own (2 pixels nearer an interrupt, at
  most 10 behind), the tiles and the figures as above at that offset, and both clips = the play area.
Painted scenery runs, after every interrupt: all 256 x 144 pixels Layer 2 shows = the backdrop model at that view, and its
  palette; after every copy, the tiles are see-through exactly on background paper. The pages it draws from are those the
  build's own start-up code makes of the picture pack on a simulated card (StartUp).
Painted scenery without its pack: the plain or the Smooth scrolling checks, and Layer 2 never on.
Deliberate faults (NEGATIVES), each of which a run must catch, show that the checks can fail. start_up_cases() takes the
start-up read through every state the pack can be in, figure_cases() every figure through the sprite code.

Hook instructions cost no time here, so interrupts land where the original's do: the pace is proven apart (games page).
Ported 2026-12-16 from the proof kept with the 1.1-1.6 builds, job for job. GPL-3.0-or-later."""
import hashlib
import os
import random
from collections import Counter

from . import new_zealand_story_backdrops as B
from . import new_zealand_story_paint as G
from . import nxb, nxbreader, z80n
from .build import rom48
from .sk import rw_simulator

FRAME_T, INT_T = 70908, 36
GAP = (0x2000, 0x4000)                  # the hooks' place in alt ROM image 1
COPY_DONE = 0xA3A3                      # the screen-copy wrapper has returned
L2_PAGES = range(84, 94)
STATE_PREFIX = 'nzs_'                   # a start state n1/s03000 is the file nzs_n1_s03000.sna

_WORLDS = ('n1_s03000', 'n1_s06000', 'n2_s02700', 'n2_s05400', 'n3_s03300', 'n3_s06300', 'n4_s02700', 'n4_s06000',
           'n5_s02700', 'n5_s06000')
_BOSSES = ('boss_lv3', 'boss_lv7', 'boss_lv11', 'boss_lv15', 'boss_lv16', 'boss_lv20')
_LONG = [(s, 3000) for s in _WORLDS] + [(s, 2500) for s in _BOSSES] + [('n1_s04200', 1500), ('n3_s03300', 1500)]
STATES = _WORLDS + ('n1_s04200',) + _BOSSES
PLAIN, SMOOTH, PAINTED, BOTH = 'default', 'Smooth scrolling', 'Painted scenery', 'Painted scenery + Smooth scrolling'
NO_PACK = ', no pack'
# (look, start state, frames)
RUNS = ([(k, s, n) for k in (PLAIN, SMOOTH) for s, n in _LONG]
        + [(k, s, 1500) for k in (PAINTED, BOTH, PAINTED + NO_PACK, BOTH + NO_PACK) for s in STATES])
# (look, start state, frames, fault): the run stops at the first difference
NEGATIVES = ([(PLAIN, 'n1_s04200', 1 if n == 'NEG_DE' else 5, n)
              for n in ('NEG_TILE', 'NEG_LAG', 'NEG_DE', 'NEG_ROW', 'NEG_PALETTE', 'NEG_OUTLINE')]
             + [(SMOOTH, 'n1_s04200', 1500, n) for n in ('NEG_SMSTEP', 'NEG_SMFIG', 'NEG_SMCLIP')]
             + [(k, s, f, n) for k, s in ((PAINTED, 'n2_s02700'), (BOTH, 'n4_s02700'))
                for n, f in (('NEG_SCROLL', 5), ('NEG_LEVEL', 5), ('NEG_OPAQUE', 6))])

ROWS = {0xFE: ['SHIFT', 'Z', 'X', 'C', 'V'], 0xFD: ['A', 'S', 'D', 'F', 'G'], 0xFB: ['Q', 'W', 'E', 'R', 'T'],
        0xF7: ['1', '2', '3', '4', '5'], 0xEF: ['0', '9', '8', '7', '6'], 0xDF: ['P', 'O', 'I', 'U', 'Y'],
        0xBF: ['ENTER', 'L', 'K', 'J', 'H'], 0x7F: ['SPACE', 'SYM', 'M', 'N', 'B']}
KEYPOS = {k: (row, bit) for row, ks in ROWS.items() for bit, k in enumerate(ks)}


def state_path(folder, state):
    return os.path.join(folder, STATE_PREFIX + state + '.sna')


def missing_states(folder):
    return [os.path.basename(state_path(folder, s)) for s in STATES if not os.path.isfile(state_path(folder, s))]


# ---------------------------------------------------------------- the machine
class Memory:
    """Eight 8K slots. 0xFF in slots 0-1 is the ROM 7FFD selects (writes dropped); a 7FFD write puts it back, as a Next's."""

    def __init__(self, banks, roms, p7, extra):
        self.roms, self.p7 = roms, p7
        self.pages = {p: memoryview(banks[p >> 1])[(p & 1) * 8192:(p & 1) * 8192 + 8192] for p in range(16)}
        self.pages.update((p, memoryview(b)) for p, b in extra.items())
        self.mmu = [0xFF, 0xFF, 10, 11, 4, 5, (p7 & 7) * 2, (p7 & 7) * 2 + 1]
        self.remap()

    def remap(self):
        rom = self.roms[self.p7 >> 4 & 1]
        self.slots = [rom[s * 8192:(s + 1) * 8192] if p == 0xFF and s < 2 else self.pages[p] for s, p in enumerate(self.mmu)]

    def out7ffd(self, v):
        self.p7 = v
        self.mmu[6], self.mmu[7] = (v & 7) * 2, (v & 7) * 2 + 1
        self.mmu[0] = self.mmu[1] = 0xFF
        self.remap()

    def __len__(self):
        return 65536

    def __getitem__(self, a):
        return self.slots[a >> 13][a & 0x1FFF]

    def __setitem__(self, a, v):
        if a > 0x3FFF or self.mmu[a >> 13] != 0xFF:
            self.slots[a >> 13][a & 0x1FFF] = v


def _rom128():
    from skoolkit import ROM128
    return open(ROM128[0], 'rb').read()


class Machine:
    """The game from a 128K .sna on a Next: MMU, NextREG, sprites, patterns and palettes modelled for the checks.
    overlay: [(address, bytes)] over the 48K ROM (alt ROM image 1); pages: the build's 8K pages from 16 on."""

    def __init__(self, sna, overlay=(), pages=None, keep_t=(), zero_t=(), skip=None):
        from skoolkit.snapshot import Snapshot
        s = Snapshot.get(sna)
        if s.machine != '128K':
            raise ValueError('%s is not a 128K snapshot' % os.path.basename(sna))
        self.banks = [bytearray(b) for b in s.memory.banks]
        roms = [bytearray(_rom128()), bytearray(rom48())]
        for at, data in overlay:
            roms[1][at:at + len(data)] = data
        self.mem = Memory(self.banks, roms, s.out7ffd, pages or {})
        self.spr_attr = [[0] * 5 for _ in range(128)]
        self.spr_i = self.spr_k = self.pat_a = self.pal_i = self.nrsel = self.frames = self.l2port = 0
        self.pat = bytearray(16384)
        self.pal = {g: [0] * 256 for g in range(8)}
        self.pal_half = None
        self.nr, self.clip, self.counts, self.held = {}, (), Counter(), frozenset()
        self.keep_t, self.zero_t, self.skip = set(keep_t), set(zero_t), dict(skip or {})
        regs = {'A': s.a, 'F': s.f, 'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'IX': s.ix, 'IY': s.iy, 'SP': s.sp, 'I': s.i, 'R': s.r,
                '^A': s.a2, '^F': s.f2, '^BC': s.bc2, '^DE': s.de2, '^HL': s.hl2, 'PC': s.pc}
        self.sim = rw_simulator()(self.mem, regs, {'im': s.im, 'iff': s.iff1, 'tstates': 0},
                                  {'fast_djnz': False, 'fast_ldir': False, 'frame_duration': FRAME_T, 'int_active': INT_T})
        self.R = self.sim.registers
        self.sim.set_tracer(self)
        z80n.install(self.sim, self.nextreg, strict=False)

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x50 <= reg <= 0x57:
            self.mem.mmu[reg - 0x50] = val
            self.mem.remap()
        elif reg == 0x40:
            self.pal_i, self.pal_half = val, None
        elif reg == 0x41:
            self._colour(val << 1 | (1 if val & 3 else 0))
        elif reg == 0x44:
            if self.pal_half is None:
                self.pal_half = val
            else:
                self._colour(self.pal_half << 1 | val & 1)
                self.pal_half = None
        elif reg == 0x1B:
            self.clip = (self.clip + (val,))[-4:]

    def _colour(self, v):
        ctl = self.nr.get(0x43, 0)
        self.pal[ctl >> 4 & 7][self.pal_i] = v
        if not ctl & 0x80:
            self.pal_i = (self.pal_i + 1) & 255

    def read_port(self, registers, port):
        if port & 1 == 0:
            v = 0xBF
            for k in self.held:
                row, bit = KEYPOS[k]
                if (port >> 8) & (row ^ 0xFF) == 0:
                    v &= ~(1 << bit)
            return v
        if port & 0xFF == 0x1F:
            return 0
        if port == 0x253B:
            r = self.nrsel
            return self.mem.mmu[r - 0x50] if 0x50 <= r <= 0x57 else self.nr.get(r, 0)
        return 0xFF

    def write_port(self, registers, port, value, offset=0):
        if port == 0x123B:
            self.l2port = value
        if port & 0x8002 == 0 and self.mem.p7 & 32 == 0:
            self.mem.out7ffd(value)
        elif port == 0x243B:
            self.nrsel = value
        elif port == 0x253B:
            self.nextreg(self.nrsel, value)
        elif port == 0x303B:
            self.spr_i, self.spr_k, self.pat_a = value & 127, 0, (value & 63) << 8 | (128 if value & 128 else 0)
        elif port & 0xFF == 0x57:
            a = self.spr_attr[self.spr_i]
            a[self.spr_k] = value
            self.spr_k += 1
            if self.spr_k == 4 and not a[3] & 0x40:
                a[4], self.spr_k = 0, 5
            if self.spr_k >= 5:
                self.spr_k, self.spr_i = 0, (self.spr_i + 1) & 127
        elif port & 0xFF == 0x5B:
            self.pat[self.pat_a] = value
            self.pat_a = (self.pat_a + 1) & 16383

    def step_frame(self, stops, on_stop):
        """To the end of the frame, and its interrupt; on_stop(pc) before the instruction at each stop address."""
        R, mem, ops = self.R, self.mem, self.sim.opcodes
        lo, hi = GAP
        keep, zero, skip = self.keep_t, self.zero_t, self.skip
        while R[25] < FRAME_T:
            pc = R[24]
            if pc in skip:                      # the pace wait: its end depends on the raster, which is not modelled
                R[24] = skip[pc]
                continue
            if pc in stops:
                on_stop(pc)
            t0 = R[25]
            ops[mem[pc]]()
            if pc in zero:
                R[25] = t0
            elif lo <= pc < hi:
                if pc not in keep:
                    R[25] = t0
                npc = R[24]
                if not lo <= npc < hi:
                    self.counts[npc] += 1
        R[25] -= FRAME_T
        self.frames += 1
        if R[26]:
            pc = R[24]
            if mem[pc] == 0x76:
                R[24] = (pc + 1) % 65536
            self.sim.accept_interrupt(R, mem, pc)


# ---------------------------------------------------------------- the build under test
class Build:
    """One build as the machine needs it: pages {8K page: bytes}, what its levels hold, the hooks' symbols.
    nex: the finished file (its own pages are used); without it (a deliberate fault) the pages just made. pack: the .nxb on
    the card for a build with Painted scenery; None: there is none."""

    def __init__(self, made, key, nex=None, pack=None):
        from . import new_zealand_story as nz
        from .nxc import nex_banks
        from .z80tonex import STUB_PAGE_LO
        pages, self.info, code, self.syms, setup = made
        self.smooth, self.bd = next((sm, bd) for k, sm, bd in nz.VARIANTS if k == key)
        self.sites, self.pack = nz.SITES, pack
        if nex is not None:
            banks = nex_banks(open(nex, 'rb').read())
            page = lambda p: banks[p // 2][(p & 1) * 8192:(p & 1) * 8192 + 8192]
            wrong = [p for p in pages if page(p) != bytes(pages[p])]
            at = nz.SETUP & 0x1FFF
            if wrong or page(STUB_PAGE_LO)[at:at + len(setup)] != setup:
                raise ValueError('%s: pages %s or the set-up differ from what the builder made' % (os.path.basename(nex), wrong))
            pages = {p: page(p) for p in set(pages) | {h for b in banks if b > 10 for h in (2 * b, 2 * b + 1)}}
        self.pages, self.setup = {p: bytes(b) for p, b in pages.items()}, setup
        self.before, self.levels = self.pages, self.info['lvinfo']         # as the .nex has them, before the start-up read
        img = self.pages[G.ALTPG]
        self.overlay = [(GAP[0], img[:len(code)])]
        if self.bd:
            a, b = self.syms['bd_start'], self.syms['bd_end']
            self.overlay.append((a, img[a - GAP[0]:b - GAP[0]]))
            start = StartUp(self, pack)
            start.run()
            if start.bad:
                raise ValueError('the start-up read: %s' % start.bad)
            self.pages = {**self.pages, **{p: bytes(start.page(p)) for p in self.pages if p >= 16 and p != STUB_PAGE_LO}}
            worlds = B.WORLDS if pack else ()
            self.info = dict(self.info, bd=B.layout(worlds)[1], lvinfo={
                lv: G.see_through(lv, b'\0' * 8192, li)[1] if G.world_of(lv) in worlds else li
                for lv, li in self.info['lvinfo'].items()})

    def machine(self, sna):
        sy = self.syms
        # the instructions a hook runs in the place of the game's own keep their time; everything else is free
        keep = {sy[n] + o for n, offs in (
            ('c_tail', (0,)), ('r_tail', (0, 1)), ('l_tail', (0,)), ('k_tail', (0,)), ('t_tail', (0, 1)), ('p_tail', (0, 1, 2)),
            ('paced_player_call', (0,)), ('fast_scroll_call', (0,)), ('fast_scenery_call', (0,)), ('fast_figures_call', (0,)),
            ('fast_copy_call', (0,)), ('irq_ei', (0,)), ('irq_reti', (0,)), ('i_tail', (0,)), ('s_tail', (0, 2, 8, 11, 14)),
            ('bd_ctail', (0,)), ('bd_itail', (0, 1, 2)), ('bd_rtail', (0,)), ('bd_ptail', (0,))) if n in sy for o in offs}
        extra = {p: bytearray(b) for p, b in self.pages.items() if p >= 16}
        if self.bd:
            extra.update((p, bytearray(8192)) for p in L2_PAGES)
        M = Machine(sna, self.overlay, extra, keep, {a for a, (_, lab) in self.sites.items() if lab in sy},
                    {sy['speed_wait']: sy['speed_wait_done']})
        for a, (orig, lab) in self.sites.items():
            if lab in sy:
                bk, off = _bank(a)
                if M.banks[bk][off:off + 3].hex() != orig:
                    raise ValueError('%s: site 0x%04X differs from the release' % (os.path.basename(sna), a))
                M.banks[bk][off:off + 3] = bytes((0xC3, sy[lab] & 255, sy[lab] >> 8))
        M.banks[7][:] = self.pages[14] + self.pages[15]
        # the state is in play: its level as the level-start hook leaves it, from the build's own page (not the model)
        pg = self.pages[G.LVBASE + level_id(M.mem)]
        M.banks[7][32:32 + 32 * pg[0]] = pg[0x500:0x500 + 32 * pg[0]]
        M.pal[2], M.pal[3] = list(self.info['spal']), [pg[0x100 + 2 * i] << 1 | pg[0x101 + 2 * i] & 1 for i in range(256)]
        return M


def _bank(a):
    return (0, a - 0xC000) if a >= 0xC000 else (2, a - 0x8000)


def level_id(m):
    lv = m[0xA402]
    return (16 if m[0x6E00] == 34 else 15) if lv in (15, 16) else lv        # 4-4 is two maps, both with 15 here


def digest(M, sites, dead):
    """The game's whole state: banks 0-6 with the patched sites put back and the dead stack blanked, and the registers."""
    bs = [bytearray(b) for b in M.banks[:7]]
    for a, (orig, _) in sites.items():
        bk, off = _bank(a)
        bs[bk][off:off + 3] = bytes.fromhex(orig)
    for a in range(M.R[12] - dead, M.R[12]):
        a &= 0xFFFF
        if a >= 0x4000:
            bs[M.mem.p7 & 7 if a >= 0xC000 else 2 if a >= 0x8000 else 5][a & 0x3FFF] = 0
    r = list(M.R)
    r[15] = 0
    return hashlib.md5(b''.join(bs) + bytes(str(r), 'ascii')).digest()


# ---------------------------------------------------------------- what the player must see
_GRID, _ROWS, _MEMS = {}, {}, {}


def grid(level):
    if level not in _GRID:
        _GRID[level] = G.Map(level).chargrid()
    return _GRID[level]


def word(m, a):
    return m[a] | m[a + 1] << 8


def tiles_wrong(M, info, level, sx, sy, rows, cols):
    """The map entries (row, column) of the tilemap that do not show the level map's char at the scroll sx, sy."""
    li, g, p = info['lvinfo'][level], grid(level), M.banks[7]
    h, w, x0, y0 = len(g), len(g[0]), sx // 8, sy // 8
    bad = []
    for r in rows:
        line = g[(y0 + r) % h]
        for c in cols:
            code = line[(x0 + c) % w]
            e = 0x1600 + (r + 4) * 80 + (c + 4) * 2
            n = p[e]
            if n != li['slot'][code] or p[e + 1] != li['attr'][code] or p[32 * n:32 * n + 32] != li['tiles'][li['slot'][code]]:
                bad.append((r, c))
    return bad


def plotted(M):
    """The figure the original is about to plot (0xDDCC): frame, x, y, mirror, sprite set."""
    m, ix = M.mem, M.R[8] << 8 | M.R[9]
    return m[(word(m, ix + 6) + m[ix + 8]) & 0xFFFF], m[ix + 4], m[ix + 5], m[ix + 11] & 1, G.setof()[m[0x9B6F]]


def figures_expected(plots, ox=0, oy=0):
    """{(x, y): colour} of the play area for the figures plotted, by the colour rules, moved by -ox, -oy."""
    out = {}
    for fr, x4, y5, mir, si in plots:
        if not 0 < fr < 0x8C or si > 4:
            continue
        s = G.SETS[si]
        if s not in _MEMS:
            _MEMS[s] = G.memory(s)
        col, d = G.figure_colours(_MEMS[s], fr, s, mir)
        if not col:
            continue
        x0, y0 = G.screen_pos(_MEMS[s], {'x4': x4, 'y5': y5}, d, mir)
        for (x, y), v in col.items():
            x, y = x0 + x - ox, y0 + y - oy
            if 0 <= x < 256 and 0 <= y < 144:
                out[x, y] = G.rgb9(v)
    return out


def figures_shown(M):
    """{(x, y): colour} of the play area, drawn from the sprite attributes, patterns and palette."""
    out = {}
    for a in M.spr_attr:
        if not a[3] & 0x80:
            continue
        x, y = a[0] | (a[2] & 1) << 8, a[1] | ((a[4] & 1) << 8 if a[3] & 0x40 else 0)
        base, pal = (a[3] & 63) << 8 | (128 if a[4] & 0x40 else 0), (a[2] >> 4) * 16
        for py in range(16):
            for px in range(16):
                b = M.pat[(base + py * 8 + px // 2) & 16383]
                v = b & 15 if px & 1 else b >> 4
                if v:
                    sx, sy = ((x + (15 - px if a[2] & 8 else px)) & 511) - 32, ((y + py) & 511) - 32
                    if 0 <= sx < 256 and 0 <= sy < 144:
                        out[sx, sy] = M.pal[2][pal + v]
    return out


def backdrop_rows(bd, level):
    """The backdrop of a whole level (and a screen past its edges), a row of Layer 2 bytes per pixel line."""
    if level not in _ROWS:
        m = G.Map(level)
        _ROWS[level] = [bytes(0x10 | B.backdrop_index(bd, 15 if level == 16 else level, x, y)
                              for x in range(m.W * 16 + 320)) for y in range(m.H * 16 + 256)]
    return _ROWS[level]


def layer2_wrong(M, bd, level, vx, vy):
    """Pixels of the play area where Layer 2 (320 x 256, through its scroll registers) is not the backdrop at vx, vy."""
    nr, rows, pages, bad = M.nr, backdrop_rows(bd, level), M.mem.pages, 0
    sx, sy = nr.get(0x16, 0) | (nr.get(0x71, 0) & 1) << 8, nr.get(0x17, 0)
    for x in range(256):
        bx = (32 + x + sx) % 320
        col, o = pages[L2_PAGES[0] + bx // 32], bx % 32 * 256
        for y in range(144):
            bad += col[o + (32 + y + sy & 255)] != rows[vy + y][vx + x]
    return bad


def paper_wrong(M, info, level):
    """Tile pixels that are see-through (0) anywhere but on background paper, or not see-through there."""
    cs, li, p, bad = G.Map(level).cs, info['lvinfo'][level], M.banks[7], 0
    for code in li['codes']:
        n, gl, back = li['slot'][code], cs.glyph(code), cs.type(code) == 0
        for y in range(8):
            for x in range(8):
                b = p[32 * n + y * 4 + x // 2]
                bad += ((b & 15 if x & 1 else b >> 4) == 0) != (back and not gl[y] & 0x80 >> x)
    return bad


# ---------------------------------------------------------------- the runs
class Run:
    """The original and one build from one start state, the same keys, in step. A fault is (check, copy, frame, detail)."""
    DEAD = 48

    def __init__(self, sna, build, seed=1):
        self.b, self.rnd, self.held = build, random.Random(seed), frozenset()
        self.M0, self.M1 = Machine(sna), build.machine(sna)
        self.rec0, self.rec1, self.faults, self.n = [], [], [], Counter()

    def fault(self, check, detail):
        self.n[check + '!'] += 1
        if self.n[check + '!'] <= 3:
            self.faults.append((check, len(self.rec1), self.M1.frames, detail))

    def keys(self, f):
        if f % 40 == 0:
            d = self.rnd.random()
            self.held = frozenset('L' if d < 0.55 else 'J' if d < 0.85 else '')
        return self.held | (frozenset('I') if f % 35 < 10 else frozenset()) | (frozenset(('SPACE',)) if f % 23 == 0 else frozenset())

    def play(self, frames, stop_first=False):
        for f in range(frames):
            self.M0.held = self.M1.held = self.keys(f)
            self.M0.step_frame(self.STOPS0, self.original)
            self.M1.step_frame(self.stops1(), self.patched)
            if stop_first and (self.faults or any(a != b for a, b in zip(self.rec0, self.rec1))):
                break
        for i, (a, b) in enumerate(zip(self.rec0, self.rec1)):
            if a != b:
                self.fault('state', 'first at copy %d' % (i + 1))
                break
        if len(self.rec0) != len(self.rec1):
            self.fault('copy count', '%d against %d' % (len(self.rec1), len(self.rec0)))
        self.n.update(runs=1, frames=self.M0.frames, copies=len(self.rec0))
        return self.n, self.faults


class Plain(Run):
    STOPS0 = {0xDDCC, 0xDAC1, COPY_DONE}

    def __init__(self, *a):
        super().__init__(*a)
        self.plots, self.cur, self.drawn = [], [], []

    def stops1(self):
        return {COPY_DONE}

    def original(self, pc):
        if pc == 0xDDCC:
            self.plots.append(plotted(self.M0))
        elif pc == 0xDAC1:
            self.cur, self.plots = self.plots, []
        else:
            self.rec0.append(digest(self.M0, self.b.sites, self.DEAD))
            self.drawn.append(self.cur)

    def patched(self, pc):
        M, info = self.M1, self.b.info
        self.rec1.append(digest(M, self.b.sites, self.DEAD))
        k = len(self.rec1)
        if k < 2:                                   # the first copy draws a view the state was not saved with
            return
        lv = level_id(M.mem)
        bad = tiles_wrong(M, info, lv, word(M.mem, 0x5CA2), word(M.mem, 0x5CA4), range(18), range(32))
        if bad:
            self.fault('tiles', '%d of 576, level %d' % (len(bad), lv))
        if M.pal[3] != info['lvinfo'][lv]['palette']:
            self.fault('tile palette', 'level %d' % lv)
        self.n['tile checks'] += 576
        want, got = figures_expected(self.drawn[k - 1] if k <= len(self.drawn) else []), figures_shown(M)
        self.n['figure pixels'] += len(want)
        if want != got:
            self.fault('figures', '%d pixels' % len(set(want.items()) ^ set(got.items())))


def s10(v):
    return (v & 1023) - 1024 if v & 512 else v & 1023


class Smooth(Run):
    """P is the game's scroll at the last copy, D the one shown: 2 pixels nearer P each interrupt, held within 10 of it at
    a copy, put on it at a level start or when more than 16 away."""
    STOPS0 = {0xDDCC, 0xDAC1, COPY_DONE}

    def __init__(self, *a):
        super().__init__(*a)
        self.plots, self.passes, self.copy, self.P, self.D, self.since, self.valid = [], [], 0, (0, 0), (0, 0), 0, False

    def stops1(self):
        return {0xD973, 0xDAC1, COPY_DONE, self.b.syms['h_irq'], self.b.syms['i_tail']}

    def original(self, pc):
        m = self.M0.mem
        if pc == 0xDDCC:
            self.plots.append(plotted(self.M0))
        elif pc == 0xDAC1:
            self.passes.append((self.plots, word(m, 0x5CA2), word(m, 0x5CA4), level_id(m)))
            self.plots = []
        else:
            self.rec0.append(digest(self.M0, self.b.sites, self.DEAD))

    @staticmethod
    def hold(p, d):
        n = s10(p - d)
        return p if abs(n) > 16 else (p - max(-10, min(10, n))) & 1023

    @staticmethod
    def step(p, d):
        n = s10(p - d)
        return p if abs(n) <= 2 else (d + (2 if n > 0 else -2)) & 1023

    def patched(self, pc):
        M = self.M1
        if pc == 0xD973:                            # a level starts: no view yet
            self.valid, self.since = False, 0
        elif pc == COPY_DONE:
            self.rec1.append(digest(M, self.b.sites, self.DEAD))
        elif pc == 0xDAC1:
            self.copy += 1
            if self.copy > len(self.passes):
                return
            P = tuple(v & 1023 for v in self.passes[self.copy - 1][1:3])
            self.D = tuple(map(self.hold, P, self.D)) if self.valid else P
            self.P, self.valid, self.since = P, True, self.since + 1
        elif pc == self.b.syms['h_irq']:
            if self.valid:
                self.D = tuple(map(self.step, self.P, self.D))
        elif self.valid and self.since >= 2 and M.nr.get(0x6B, 0) & 0x80:
            self.check()

    def check(self):
        M, info = self.M1, self.b.info
        plots, rx, ry, lv = self.passes[self.copy - 1]
        ox, oy = (s10(d - p) for d, p in zip(self.D, self.P))
        self.n['interrupts checked'] += 1
        self.n['interrupts gliding'] += bool(ox or oy)
        got = ((M.nr.get(0x2F, 0) & 3) << 8 | M.nr.get(0x30, 0), M.nr.get(0x31, 0))
        if got != (ox if ox >= 0 else 320 + ox, oy & 255):
            self.fault('offset', '%s for %d, %d' % (got, ox, oy))
        bad = tiles_wrong(M, info, lv, rx, ry, range(oy // 8, (143 + oy) // 8 + 1), range(ox // 8, (255 + ox) // 8 + 1))
        if bad:
            self.fault('tiles', '%d shown, level %d' % (len(bad), lv))
        if M.pal[3] != info['lvinfo'][lv]['palette']:
            self.fault('tile palette', 'level %d' % lv)
        want, shown = figures_expected(plots, ox, oy), figures_shown(M)
        if want != shown:
            self.fault('figures', '%d pixels at offset %d, %d' % (len(set(want.items()) ^ set(shown.items())), ox, oy))
        if M.clip != (16, 143, 32, 175):
            self.fault('clip', str(M.clip))


class _NoPack:
    """Painted scenery on without its pack: what the look without it shows, and Layer 2 never on."""
    DEAD = 160                                      # the backdrop hooks' calls go deeper below SP than the colour's

    def patched(self, pc):
        super().patched(pc)
        self.n['Layer 2 off checks'] += 1
        if self.M1.l2port & 2:
            self.fault('Layer 2 on', 'without a pack')


class PlainNoPack(_NoPack, Plain):
    pass


class SmoothNoPack(_NoPack, Smooth):
    pass


class Backdrops(Run):
    STOPS0 = {COPY_DONE}
    DEAD = 160

    def __init__(self, *a):
        super().__init__(*a)
        self.view = None

    def stops1(self):
        return {COPY_DONE, 0xDAC4, 0xA407}

    def original(self, pc):
        self.rec0.append(digest(self.M0, self.b.sites, self.DEAD))

    def patched(self, pc):
        M, m, info = self.M1, self.M1.mem, self.b.info
        if pc == 0xDAC4:
            self.view = word(m, 0x5CA2), word(m, 0x5CA4)
        elif pc == COPY_DONE:
            self.rec1.append(digest(M, self.b.sites, self.DEAD))
            if len(self.rec1) > 1:
                bad = paper_wrong(M, info, level_id(m))
                if bad:
                    self.fault('paper', '%d tile pixels' % bad)
        elif not M.l2port & 2 or self.view is None:
            self.n['interrupts without Layer 2'] += 1
        else:
            vx, vy = (word(M.banks[7], 0x2028), word(M.banks[7], 0x202A)) if self.b.smooth else self.view
            self.n['Layer 2 checks'] += 1
            bad = layer2_wrong(M, info['bd'], level_id(m), vx, vy)
            if bad:
                self.fault('Layer 2', '%d of 36864 pixels, level %d at %d, %d' % (bad, m[0xA402], vx, vy))
            w, s, _ = info['bd']['levels'][m[0xA402]]
            pal = info['bd']['worlds'][w]['pals'][s]
            if M.pal[1][16:16 + len(pal)] != list(pal):
                self.fault('Layer 2 palette', 'level %d' % m[0xA402])


LOOKS = {PLAIN: ('sprites', Plain), SMOOTH: ('smooth', Smooth), PAINTED: ('backdrops', Backdrops),
         BOTH: ('smooth_backdrops', Backdrops), PAINTED + NO_PACK: ('backdrops', PlainNoPack),
         BOTH + NO_PACK: ('smooth_backdrops', SmoothNoPack)}


# ---------------------------------------------------------------- the start-up read
CARD_PATH = 'c:/nxc/pack.nxb'
CARD_MS_PER_KB, CARD_OPEN_MS = 66 / 40, 11          # the card in the owner's Next, measured 2026-12-15


class Slots:
    """64K in eight slots, each one of the pages (bytearrays; one page at two slots is one memory, as on a Next)."""

    def __init__(self):
        self.at = [bytearray(8192) for _ in range(8)]

    def __len__(self):
        return 65536

    def __getitem__(self, a):
        return self.at[a >> 13][a & 0x1FFF]

    def __setitem__(self, a, v):
        if isinstance(a, slice):                    # a card read's bytes
            for k, b in enumerate(v, a.start):
                self.at[k >> 13][k & 0x1FFF] = b
        else:
            self.at[a >> 13][a & 0x1FFF] = v


class StartUp(nxbreader.Machine):
    """The set-up's last part (packread on: the pack's reader at slot 7, nxb_run, slot 7 as the start-up tail wants it) as
    the start-up stub runs it, on nexclash/nxbreader.py's card. card: {path: bytes}; path: what the loader writes."""
    SLOTS = {0x54: 4, 0x55: 5, 0x56: 6, 0x57: 7}
    JUNK = bytes((i * 7 + 0x5A) & 255 for i in range(8192))     # a page no build lists is not zeros on a Next
    STOP = 0xBFF0

    def __init__(self, build, pack, card=None, path=CARD_PATH):
        from skoolkit.simulator import Simulator
        from . import new_zealand_story as nz
        from .z80tonex import STUB_PAGE_HI, STUB_PAGE_LO
        self.pages = {p: bytearray(b) for p, b in build.before.items() if p >= 16}
        reader = bytearray(self.pages[nz.PACK_PAGE])
        if not reader[nxb.READER_PATH] and path:
            reader[nxb.READER_PATH:nxb.READER_PATH + len(path) + 1] = path.encode() + b'\0'
        path = bytes(reader[nxb.READER_PATH:nxb.READER_PATH + 256]).split(b'\0')[0].decode()
        self.pages[nz.PACK_PAGE] = reader
        stub = bytearray(8192)
        stub[nz.SETUP & 0x1FFF:(nz.SETUP & 0x1FFF) + len(build.setup)] = build.setup
        self.pages[STUB_PAGE_LO] = stub
        self.card = ({path: pack} if pack else {}) if card is None else {path: card}
        self.nr = {0x07: 1, 0x0A: 0x01, 0x8C: 0x80, 0x50: 0xFF, 0x51: 0xFF, 0x54: 4, 0x55: 5, 0x56: STUB_PAGE_LO, 0x57: STUB_PAGE_HI}
        self.m = Slots()
        for reg, slot in self.SLOTS.items():
            self.m.at[slot] = self.page(self.nr[reg])
        self.sim = Simulator(self.m, {'SP': 0xDFF0})
        self.R, self.syms, self.start = self.sim.registers, build.syms, build.syms['packread']
        self.sel, self.files, self.calls, self.bad = 0, {}, [], []
        z80n.install(self.sim, self.nextreg)
        self.sim.set_tracer(self)

    def nextreg(self, reg, val):
        if reg in self.SLOTS:
            self.m.at[self.SLOTS[reg]] = self.page(val)
        self.nr[reg] = val

    def page(self, p):
        return self.pages.setdefault(p, bytearray(self.JUNK))

    def run(self, limit=50000000):
        """-> T-states. What it does not give back goes into self.bad."""
        R, m, ops, n = self.R, self.m, self.sim.opcodes, 0
        want = dict(self.nr)
        want[0x57] = 1
        sp = R[12] - 2
        m[sp], m[sp + 1] = self.STOP & 255, self.STOP >> 8
        R[12], R[24], R[26], t0 = sp, self.start, 0, R[25]
        while R[24] != self.STOP:
            if R[24] == 0x0008 and self.nr[0x0A] & 0x10:
                self.esx()
                continue
            ops[m[R[24]]]()
            n += 1
            if n > limit:
                raise RuntimeError('the start-up read: no return (PC %04X)' % R[24])
        if R[12] != sp + 2 or R[26] or self.nr != want:
            self.bad.append('stack, interrupts or registers not given back: %s' % {k: v for k, v in self.nr.items() if v != want.get(k)})
        return R[25] - t0


def start_up_cases(build, pack):
    """The start-up read of a build with Painted scenery (pack: its .nxb) -> Counter, names ending in '!' the failures;
    'T read': its T-states with the whole pack. Every page but the reader's, its buffer and the stub's is compared."""
    from . import recipe_codecs as codecs
    from . import new_zealand_story as nz
    from .z80tonex import STUB_PAGE_HI, STUB_PAGE_LO
    C = Counter()
    before = {p: b for p, b in build.before.items() if p >= 16 and p not in (nz.PACK_PAGE, STUB_PAGE_LO)}
    aside = set(range(84, 92)) | {nz.PACK_PAGE, STUB_PAGE_LO, STUB_PAGE_HI}

    def check(ok, name):
        C[name + (' ok' if ok else '!')] += 1

    def expect(worlds):
        pages = {**before, **B.layout(worlds)[0]}
        for lv in range(21):
            if G.world_of(lv) in worlds:
                p = G.LVBASE + lv
                pages[p] = G.see_through(lv, before[p], build.levels[lv])[0]
        return pages

    def case(name, worlds, card=pack, path=CARD_PATH):
        mc = StartUp(build, None, card=card, path=path) if card is not None else StartUp(build, None, path=path)
        t = mc.run()
        want = expect(worlds)
        wrong = [p for p in sorted(set(mc.pages) - aside) if mc.page(p) != want.get(p, mc.JUNK)]
        check(not wrong, '%s: pages as they must be' % name)
        check(not mc.bad, '%s: registers, slots, speed, automap and every card call right' % name)
        if wrong:
            C['%s: pages %s!' % (name, wrong)] += 1
        return mc, t

    everyone = tuple(B.WORLDS)
    mc, C['T read'] = case('the pack beside the patch', everyone)
    failed = lambda mc, w: mc.page(nz.PACK_PAGE)[build.syms['nxb_bad'] - 0xE000] == 1 << w - 1
    if not build.before[nz.PACK_PAGE][nxb.READER_PATH]:
        mc, _ = case('no path (Painted scenery without the loader\'s path)', (), path=None)
        check(mc.calls == [], 'no path: no card call')
    mc, _ = case('no pack on the card', (), card=None)
    check(mc.calls == [0x9A], 'no pack: one F_OPEN, nothing more')
    entries = {nxb.key(nxb.KIND_PLACE, w): nxb.entry(pack, nxb.key(nxb.KIND_PLACE, w)) for w in B.WORLDS}

    def other(gid=B.GAME_ID, fits=B.FITS, codec=B.CODEC, e=entries):
        return nxb.write(None, B.SYSTEM, gid, fits, codec, e)
    for w in B.WORLDS:
        off, length, _ = nxb.find(pack, nxb.key(nxb.KIND_PLACE, w))
        hurt = bytearray(pack)
        hurt[off + length // 2] ^= 1
        rest = tuple(x for x in everyone if x != w)
        mc, _ = case('world %d\'s entry damaged (one bit)' % w, rest, card=bytes(hurt))
        check(failed(mc, w), 'world %d\'s entry damaged: marked failed' % w)
        case('world %d\'s entry missing' % w, rest, card=other(e={k: v for k, v in entries.items() if k != nxb.key(0, w)}))
    for name, at in (('header', 100), ('table', 520)):
        hurt = bytearray(pack)
        hurt[at] ^= 1
        case('the %s damaged' % name, (), card=bytes(hurt))
    case('another game\'s pack', (), card=other(gid='another-game-1986'))
    case('pictures made for another build (fits)', (), card=other(fits='new-zealand-story.backdrops.2'))
    case('another codec', (), card=other(codec='nxc.layer2-320x256-zx0@1'))
    first = entries[nxb.key(0, 1)]
    room = B.PLACE[1][2]
    for name, e in (('a level past the last', first[:128] + b'\x15' + first[129:]),
                    ('a stage past the last', first[:129] + b'\x04' + first[130:]),
                    ('a tile set longer than its place', first[:148] + (room + 1).to_bytes(2, 'little') + first[150:]),
                    ('an entry longer than its window', first + bytes(0x4000 - len(first))),
                    ('an entry with no tile set', first[:150])):
        mc, _ = case('an entry that breaks the codec, its CRC right: %s' % name, everyone[1:],
                     card=other(e={**entries, nxb.key(0, 1): e}))
        check(failed(mc, 1), '%s: marked failed' % name)
    check(codecs.nzs_backdrop_decode(first) == B.tile_set(1), 'the toolkit reads the entry back as it was made')
    return C


START_UP_FAULTS = {
    'an entry never checked against the codec (pk_check: OR A / RET)': ('pk_check', b'\xB7\xC9'),
    'the CRC-32 never compared (nxb_crc_cmp: OR A / RET)': ('nxb_crc_cmp', b'\xB7\xC9'),
    'another game\'s pack accepted (nxb_idcmp: XOR A / RET)': ('nxb_idcmp', b'\xAF\xC9'),
    'a level\'s tiles not made see-through (pk_level: RET)': ('pk_level', b'\xC9'),
}


def start_up_negatives(build, pack):
    """{the fault: caught}."""
    import copy
    from . import new_zealand_story as nz
    out = {}
    for name, (label, code) in START_UP_FAULTS.items():
        q, page = copy.copy(build), bytearray(build.before[nz.PACK_PAGE])
        at = build.syms[label] - 0xE000
        page[at:at + len(code)] = code
        q.before = {**build.before, nz.PACK_PAGE: bytes(page)}
        q.pages = q.before
        try:
            out[name] = any(k.endswith('!') for k in start_up_cases(q, pack))
        except RuntimeError:
            out[name] = True
    return out


def read_time(t, pack):
    """The start-up read's T-states at 28 MHz and the card's time for the pack -> milliseconds."""
    return t / 28000 + CARD_OPEN_MS + CARD_MS_PER_KB * len(pack) / 1024


# ---------------------------------------------------------------- every figure through the sprite code
def figure_cases(build, sna):
    """Every frame of every sprite set, both ways round, the bosses the replays do not reach among them, put in the build's
    figure list in the place of the game's at a copy: the sprites shown must be the figure by the colour rules.
    -> (cases, [wrong])."""
    M = build.machine(sna)
    jobs = [[(n, 64, 120, mir, si)] for si, _, n in G.frame_list() for mir in (0, 1)]
    jobs += [[(20, 40, 100, 0, 2), (21, 70, 140, 0, 2)], [(20, 60, 110, 0, 3), (21, 40, 140, 0, 3), (22, 90, 140, 0, 3),
             (23, 30, 60, 0, 3)], [(20, 40, 90, 0, 4), (21, 90, 140, 1, 4)], [(20, 64, 100, 0, 1), (21, 90, 60, 0, 1)]]   # whole bosses
    jobs.append([(n, 10 + 12 * i, 40 + 6 * i, i & 1, 0) for i, n in enumerate((1, 8, 20, 26, 34, 45, 52, 67, 77, 80, 83, 86, 109, 115))])
    total, wrong, cur, frames = len(jobs), [], None, 0

    def stop(pc):
        nonlocal cur
        if pc == 0xDAC1 and jobs:
            cur, p = jobs.pop(0), M.banks[7]
            for i, f in enumerate(cur):
                p[0x2100 + 6 * i:0x2106 + 6 * i] = bytes(f + (0,))
            p[0x2003] = len(cur)
        elif pc == 0xDB25 and cur is not None:
            if figures_expected(cur) != figures_shown(M):
                wrong.append(cur)
            cur = None
    while (jobs or cur is not None) and frames < 40000:
        M.step_frame({0xDAC1, 0xDB25}, stop)
        frames += 1
    return total - len(jobs) - (cur is not None), wrong


# ---------------------------------------------------------------- all of them, side by side
_BUILDS = {}                                        # {(build, pack there, fault): Build}: a worker's, or its parent's when forked
_FROM = {}                                          # what a worker makes them from


def _start(z80, tapes, nexes, states, pack):
    _FROM.update(z80=z80, tapes=tapes, nexes=nexes, states=states, pack=pack)


def _build(look, fault=None):
    """A look's finished .nex, or the same build with a deliberate fault."""
    import tempfile
    from . import new_zealand_story as nz
    key, bare = LOOKS[look][0], look.endswith(NO_PACK)
    if (key, bare, fault) not in _BUILDS:
        if G.blocks() is None:
            nz.load_game(_FROM['z80'], _FROM['tapes'])
        smooth, bd = next((s, b) for k, s, b in nz.VARIANTS if k == key)
        with tempfile.TemporaryDirectory(prefix='nzs_') as wd:
            _BUILDS[key, bare, fault] = Build(nz.variant(wd, smooth, bd, fault), key, None if fault else _FROM['nexes'][key],
                                              None if bare else _FROM['pack'])
    return _BUILDS[key, bare, fault]


def job(args):
    """One run -> (its args, Counter, faults)."""
    look, state, frames = args[:3]
    fault = args[3] if len(args) > 3 else None
    n, faults = LOOKS[look][1](state_path(_FROM['states'], state), _build(look, fault)).play(frames, stop_first=bool(fault))
    return args, n, faults


def replay(z80, tapes, nexes, states, pack, jobs, workers=None, progress=None):
    """Every job in processes side by side (NEXCLASH_WORKERS; default the cores less two, at most 24)
    -> [(job, Counter, faults)] in the jobs' order. nexes: {build: its .nex}; pack: the .nxb's bytes."""
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor
    workers = workers or int(os.environ.get('NEXCLASH_WORKERS', 0)) or max(1, min(24, (os.cpu_count() or 2) - 2))
    order = sorted(jobs, key=lambda j: (len(j) > 3, -j[2] * (1 if j[0] == PLAIN else 2)))          # the long ones first
    init = (z80, list(tapes), dict(nexes), states, pack)
    _BUILDS.clear()
    _start(*init)
    for look in {j[0] for j in jobs if len(j) == 3}:        # the finished builds once, here: forked workers have them
        _build(look)
    if workers == 1:
        return [job(j) for j in jobs]
    out = {}
    context = mp.get_context('fork' if 'fork' in mp.get_all_start_methods() else 'spawn')
    with ProcessPoolExecutor(min(workers, len(order)), mp_context=context, initializer=_start, initargs=init) as pool:
        for r in pool.map(job, order):
            out[r[0]] = r
            if progress:
                progress(r)
    return [out[j] for j in jobs]


def verify(z80, tapes, nexes, states, pack, stop=None, progress=None):
    """The runs of the finished builds (stop: the first frames of each) -> ({look: Counter}, {look: faults})."""
    jobs = [(k, s, min(n, stop) if stop else n) for k, s, n in RUNS]
    C, faults = {k: Counter() for k in LOOKS}, {k: [] for k in LOOKS}
    for (k, s, _), n, bad in replay(z80, tapes, nexes, states, pack, jobs, progress=progress):
        C[k].update(n)
        faults[k] += [(s,) + x for x in bad]
    return C, faults


def negatives(z80, tapes, nexes, states, pack, progress=None):
    """{'fault (look)': the checks that caught it}; an empty list is a fault nobody saw."""
    return {'%s (%s)' % (n, k): sorted({x[0] for x in bad})
            for (k, _, _, n), _, bad in replay(z80, tapes, nexes, states, pack, NEGATIVES, progress=progress)}
