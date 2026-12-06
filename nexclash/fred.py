"""Fred (Indescomp, 1983, 48K; the Spanish tape) - engine 'fred': figures as hardware sprites over the game's own
cell-map repaint. Facts, decisions and limits: games/fred.md; hooks and their design: asm/fred_hooks.asm.

The game stamps every figure into a 32 x 30 cell map (0x6409: consecutive tile numbers with the figure's ink), repaints
the 24 x 22 window from the map (0x6391, 8.4 frames, top to bottom) and takes the stamps out again (0x64F1). The build
logs the stamps, takes the sprite figures out of the map for the repaint only, and shows them as sprites, each switched
when the repaint reaches the figure's middle row. The exit hatch, "Fred outside" and the tombstone stay in the map (they
start no sprite frame), and the game-over repaint keeps every figure there.

The game reads the whole ROM as random data, so the build gives it Sinclair's ROM: alt ROM image 1 whole, no hook
byte in it. The Next's own ROM3 (NextZXOS) has other bytes and an IM 1 handler that calls 0x386E: with a RAM page at
slot 1 and interrupts on it runs into that page (the first build did, in OverSpec; the simulator's ROM is Sinclair's).
"""
import collections
import hashlib
import os

from . import enginekit, runchecks
from .hooklib import CMP_R as CMP  # noqa: F401 - every register, R included (ENGINE_CONTRACT)

RECORD = 'fred'
PUBLISHER = 'Indescomp, 1983'
TAPE = 'Fred (1983)(Indescomp)(es).tap'
TAPE_SHA256 = '37613b12b06415135be654be774b10998d370002d723d7979ae23a90cea79ee2'
START_PC = 0x764D                               # RANDOMIZE USR 30285
ENERGY = (0x79C3, 0x3D, 0x00)                   # infinite energy: POKE 31171,0 (the recording was made with it)
DECISIONS = {'figures': 'every figure a sprite but the exit hatch, "Fred outside" and the tombstone',
             'scenery': 'on the ULA, repainted by the game as before', 'body': 'solid (black body, 1-pixel edge)',
             'schedule': "each figure's sprites when the repaint reaches its middle row; no raster check",
             'colours': "the figures' own inks; red while hit and the death cycle follow the ink",
             'target': 'the tape; infinite energy is a trainer, off'}

MAP, WINP, TILES = 0xECC0, 0x638F, 0x9400
S_SAVE, S_FIRST, S_MAP, S_ROWS, S_COLS, U_MAP, U_SAVE = 0x6436, 0x643A, 0x643C, 0x6411, 0x6413, 0x643E, 0x6440
STAMP, UNSTAMP, COMPOSE, ROWEND, BUILD, CLEAR = 0x6409, 0x64F1, 0x6391, 0x63DB, 0x6460, 0x7AE3
GAMEOVER = 0x7C02
TRAMP, TRAMP_END, TAIL_ADDR = 0xB82E, 0xBB00, 0xBB00
HOOKPG, PATPG0, GAMEPG3 = 21, 24, 11
ROMPG, REGS = 27, 0x3900                        # the start-up register block's RAM page (the ROM's upper half + 20 bytes)
START_RESUME, START_SP = 0x7650, 0xDEA8         # the game's first instruction is LD SP,0xDEA8
VARS, KEYS, T2F, FRM, LOGBASE, LOGEND, LOGMAX, FIGMAX = 0x2800, 0x2B00, 0x3000, 0x3280, 0x3440, 0x4000, 40, 32
RUNTIME = ((0x2800, 0x3000), (0x3440, 0x4000))  # the hook page's run-time bytes (unit states restore only these)

SITES = {   # addr: (original, trampoline symbol, resume or None = the routine's return, kind)
    STAMP: ('2a3664', 't_stamp', None, 'stamp'),
    UNSTAMP: ('2a3e64', 't_unst', None, 'un-stamp'),
    COMPOSE: ('2a8f63', 't_comp', None, 'repaint'),
    ROWEND: ('0d20bb', 't_row', None, 'row end'),
    BUILD: ('ed5b49', 't_build', 0x6464, 'map build'),
    CLEAR: ('21c0ec', 't_clear', 0x7AE6, 'map clear'),
    START_PC: ('31a8de', 't_start', START_RESUME, 'start'),     # once: the ROM back at slot 1 (no recording runs it)
}
INTERIORS = tuple(a + k for a in SITES for k in (1, 2) if a + k != ROWEND + 1) + (BUILD + 3,)
SEQUEL = ROWEND + 1                             # the JR NZ after the row end's DEC C: reached from it only

# sprite figures: name, first tile, columns, rows, frames (games/fred.md "Figure classes"); back to front is the
# game's stamp order, which the log keeps
FIGS = (('fred', 160, 4, 4, 10), ('rat', 320, 2, 1, 4), ('drop', 328, 2, 1, 7), ('ghost', 342, 3, 4, 4),
        ('mummy', 390, 3, 4, 7), ('vampire', 474, 3, 2, 4), ('chameleon', 498, 1, 2, 8), ('skeleton', 514, 4, 4, 8),
        ('arm', 642, 3, 2, 4), ('bullet', 666, 3, 2, 1), ('puff', 672, 3, 2, 3), ('pickup', 690, 2, 2, 8))
GFX = (TILES + 8 * 160, TILES + 8 * 722)        # the sprite figures' tile bytes
LOADING = (58, 'af6665d4870c70ea5a0df512bd3fd3193500d1dc4c19c5994a69cdc76cf225cc')   # the picture in the tape file
PALETTE = (0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)   # BRIGHT colour n, as the setup writes it


def load_profile():
    return enginekit.load_profile(RECORD)


def is_fred(snap):
    try:
        return enginekit.signature_matches(snap, load_profile(), '48K')
    except FileNotFoundError:
        return False


# ------------------------------------------------------------------------------------------ figures -> patterns

def figure_bits(mem, first, cols, rows):
    """The figure's ink pixels from its tiles (row-major, 8 bytes a tile, bit 7 left). -> rows of 0 / 1."""
    w, h = cols * 8, rows * 8
    ink = [[0] * w for _ in range(h)]
    for r in range(rows):
        for c in range(cols):
            a = TILES + 8 * ((first + r * cols + c) & 0x1FFF)
            for y in range(8):
                b = mem[a + y]
                for x in range(8):
                    if b & (0x80 >> x):
                        ink[r * 8 + y][c * 8 + x] = 1
    return ink


def body(ink, solid=True):
    """-> rows of 0 transparent, 1 ink, 2 black. Solid: the ink, the gaps it encloses and a 1-pixel edge, inside the
    figure's own box (the rule the design stills showed)."""
    h, w = len(ink), len(ink[0])
    out = [list(r) for r in ink]
    if not solid:
        return out
    seen = [[0] * (w + 2) for _ in range(h + 2)]
    stack = [(0, 0)]
    while stack:                                # flood the outside
        y, x = stack.pop()
        if not (0 <= y < h + 2 and 0 <= x < w + 2) or seen[y][x]:
            continue
        if 1 <= y <= h and 1 <= x <= w and ink[y - 1][x - 1]:
            continue
        seen[y][x] = 1
        stack += [(y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)]
    for y in range(h):
        for x in range(w):
            if ink[y][x]:
                continue
            if not seen[y + 1][x + 1] or any(0 <= y + dy < h and 0 <= x + dx < w and ink[y + dy][x + dx]
                                             for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                out[y][x] = 2
    return out


def is_solid(solid, name):
    return solid if isinstance(solid, bool) else name in solid


def tables(mem, solid=True):
    """-> (pattern bytes, 128 a pattern; the tile -> frame table; the frame table; {first tile: (name, cols, rows,
    [pattern or None] x 4)}). solid: True, False or the names of the solid figures (a rebuild, not a rewrite)."""
    pats, index, frames = [], {}, {}
    t2f, frm = bytearray(b'\xff' * 602), bytearray()
    for name, first, cols, rows, n in FIGS:
        for f in range(n):
            t = first + f * cols * rows
            px = body(figure_bits(mem, t, cols, rows), is_solid(solid, name))
            quads = []
            for qy in (0, 16):
                for qx in (0, 16):
                    pix = [px[y][x] if y < rows * 8 and x < cols * 8 else 0
                           for y in range(qy, qy + 16) for x in range(qx, qx + 16)]
                    if not any(pix):
                        quads.append(None)
                        continue
                    key = bytes(pix)
                    if key not in index:
                        index[key] = len(pats)
                        pats.append(bytes(pix[i] << 4 | pix[i + 1] for i in range(0, 256, 2)))
                    quads.append(index[key])
            t2f[t - 160] = len(frm) // 6
            frm += bytes([cols, rows] + [0xFF if q is None else q for q in quads])
            frames[t] = (name, cols, rows, quads)
    if len(pats) > 192 or len(frm) > LOGBASE - FRM:
        raise ValueError('%d patterns, %d frame bytes: more than the pages hold' % (len(pats), len(frm)))
    return b''.join(pats), bytes(t2f), bytes(frm), frames


class FredPatch:
    name = 'Fred figures -> hardware sprites over the cell-map repaint (RAM trampolines, hook page at slot 1 inside ' \
           'a hook, Sinclair\'s ROM as the alt ROM)'
    ram_slot1_after_alt = True                  # the tail's register block is read from RAM (page ROMPG) ...
    altrom = (0x2000, 0x2000)                   # ... and alt image 1 is Sinclair's ROM with no byte of the build's
    slot1 = (ROMPG, REGS)

    def __init__(self, mem, prof=None, solid=True):
        """mem: the game's 64K (the figures' tiles are read from it)."""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.tramp = bytes.fromhex(h['tramp'])
        self.code = bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.solid = solid
        self.gfx = hashlib.md5(bytes(mem[GFX[0]:GFX[1]])).hexdigest()
        pats, t2f, frm, self.frames = tables(mem, solid)
        self.npat = len(pats) // 128
        self.patterns = pats + bytes(3 * 8192 - len(pats))
        self.set_page(self.code)
        page = bytearray(self.hook_page_data)
        page[T2F - 0x2000:T2F - 0x2000 + 602] = t2f
        page[FRM - 0x2000:FRM - 0x2000 + len(frm)] = frm
        self.hook_page_data = bytes(page)
        from .z80tonex import rom48
        self.page = bytes(rom48()[0x2000:0x4000])   # slot 1 from the tail to the game's first instruction only
        if any(b != 0xFF for b in self.page[REGS - 0x2000:REGS - 0x2000 + 20]):
            raise ValueError('the register block would not sit on FF bytes of the ROM')
        self.extra_banks = {12: self.patterns[:16384], 13: self.patterns[16384:] + self.page}
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True         # NEXLOAD leaves its own bytes in 0x5B00-0x5BFF: the snapshot's go back
        self.tail_addr = TAIL_ADDR
        self.max_tail = 256
        self.set_sites()

    def set_page(self, code):
        """The hook page's code (tables and run-time bytes kept): the negative controls swap it."""
        page = bytearray(getattr(self, 'hook_page_data', None) or bytes(8192))
        if len(code) > VARS - 0x2000:
            raise ValueError('hook code too long')
        page[:len(code)] = code
        if not getattr(self, 'hook_page_data', None):
            page[KEYS - 0x2000:KEYS - 0x2000 + 128] = b'\xff' * 128
            page[VARS + 1 - 0x2000:VARS + 3 - 0x2000] = LOGBASE.to_bytes(2, 'little')
        self.hook_page_data = bytes(page)

    def set_sites(self):
        if len(self.tramp) > TRAMP_END - TRAMP:
            raise ValueError('trampolines too long')
        self.sites = [(a, bytes.fromhex(s[0]), b'\xC3' + self.syms[s[1]].to_bytes(2, 'little'))
                      for a, s in SITES.items()]
        self.sites.append((TRAMP, bytes(len(self.tramp)), self.tramp))

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Fred patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        if any(ram[TRAMP - 0x4000:0xBC00 - 0x4000]):
            raise ValueError('0xB82E-0xBBFF is not empty in this snapshot (trampolines and tail)')
        if hashlib.md5(bytes(ram[GFX[0] - 0x4000:GFX[1] - 0x4000])).hexdigest() != self.gfx:
            raise ValueError('the figure tiles differ from the ones the patterns were built from')
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.banks[0] = bytes(ram[32768:49152])


def memory_of(z80):
    """The .z80's 64K address space (ROM area zero)."""
    from skoolkit.snapshot import Snapshot
    return bytes(Snapshot.get(z80).memory[0:65536])


def start_state(tape, out_z80):
    """The tape's start state: SkoolKit tap2sna loads it and stops at RANDOMIZE USR 30285. Deterministic: the same
    tape gives the same .z80 (SkoolKit version pinned in requirements.txt). -> out_z80."""
    import shutil
    import tempfile
    from skoolkit.tap2sna import main as tap2sna
    tmp = tempfile.mkdtemp()
    cwd = os.getcwd()
    try:
        shutil.copy(tape, os.path.join(tmp, 'g.tap'))
        os.chdir(tmp)                           # tap2sna reads a drive letter as a URL: relative names only
        tap2sna(['--start', str(START_PC), 'g.tap', 'g.z80'])
        os.chdir(cwd)
        shutil.copy(os.path.join(tmp, 'g.z80'), out_z80)
    finally:
        os.chdir(cwd)
        shutil.rmtree(tmp, ignore_errors=True)
    from skoolkit.snapshot import Snapshot
    s = Snapshot.get(str(out_z80))
    if s.pc != START_PC or not is_fred(s):
        raise ValueError('%s: the tape did not reach 0x%04X as Fred (PC 0x%04X)' % (tape, START_PC, s.pc))
    return out_z80


# ------------------------------------------------------------------------------------------ the Next the hooks see

class Next:
    """Sprite attributes and patterns, NextReg 7 with the T spent at each clock, and the two MMU slots the hooks page
    (the hook page at slot 1, a pattern page at slot 3), swapped into the simulator's flat memory. Kept from one hook
    to the next: the patched machine's own state. Slot 1 outside a hook is the ROM (0xFF: the alt ROM image, which is
    Sinclair's ROM, the simulator's own), or before the game's first instruction the register block's page (ROMPG)."""

    def __init__(self, patch):
        self.patch = patch
        self.page = bytearray(patch.hook_page_data)
        self.rompage = bytearray(patch.page)
        self.rompage[REGS - 0x2000:REGS - 0x2000 + 20] = b'\xA5' * 20      # the unit test puts the stub's bytes here
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(16384)
        self.nr = {7: 0, 0x51: 0xFF, 0x53: GAMEPG3}
        self.sel = self.pidx = self.aidx = 0
        self.t = collections.Counter()          # T in the patched runs, by clock
        self.bad, self.log, self.ports = [], [], []
        self.row = None
        self.uploads = 0

    def attach(self, sim):
        from .z80n import install
        self.sim, self.R, self.mem = sim, sim.registers, sim.memory
        self.rom1 = bytes(self.mem[0x2000:0x4000])
        if self.nr[0x51] == ROMPG:
            self.mem[0x2000:0x4000] = self.rompage
        self.mark = self.R[25]
        install(sim, self.nextreg)
        sim.set_tracer(self)

    def detach(self):
        self.t[self.nr[7] & 3] += self.R[25] - self.mark
        self.sim = self.R = self.mem = None

    def nextreg(self, reg, v):
        if reg == 7:
            self.t[self.nr[7] & 3] += self.R[25] - self.mark
            self.mark = self.R[25]
            v &= 3
        elif reg == 0x51:
            if v == HOOKPG and self.nr[0x51] in (0xFF, ROMPG):
                if self.nr[0x51] == ROMPG:
                    self.rompage[:] = self.mem[0x2000:0x4000]
                self.mem[0x2000:0x4000] = self.page
            elif v in (0xFF, ROMPG) and self.nr[0x51] == HOOKPG:
                self.page[:] = self.mem[0x2000:0x4000]
                self.mem[0x2000:0x4000] = self.rom1 if v == 0xFF else self.rompage
            else:
                self.bad.append('slot 1 set to page %d from %d' % (v, self.nr[0x51]))
        elif reg == 0x53:
            if PATPG0 <= v < PATPG0 + 3 and self.nr[0x53] == GAMEPG3:
                self.game3 = bytes(self.mem[0x6000:0x8000])
                self.mem[0x6000:0x8000] = self.patch.patterns[(v - PATPG0) * 8192:(v - PATPG0 + 1) * 8192]
            elif v == GAMEPG3 and self.nr[0x53] != GAMEPG3:
                k = (self.nr[0x53] - PATPG0) * 8192
                if self.mem[0x6000:0x8000] != self.patch.patterns[k:k + 8192]:
                    self.bad.append('a pattern page was written')
                self.mem[0x6000:0x8000] = self.game3
            else:
                self.bad.append('slot 3 set to page %d from %d' % (v, self.nr[0x53]))
        elif reg == 0x34:
            self.aidx = v & 127
        elif 0x35 <= reg <= 0x39:
            self.attr[self.aidx][reg - 0x35] = v
            if reg == 0x38:
                self.log.append((self.row, self.aidx, bool(v & 0x80)))
        else:
            self.bad.append('NextReg %02X written' % reg)
        self.nr[reg] = v

    def read_port(self, regs, port):
        if port == 0x253B:
            if self.sel == 7:
                s = self.nr[7] & 3
                return s << 4 | s               # actual speed in bits 5:4, programmed in 1:0
            return self.nr.get(self.sel, 0)
        if port == 0x243B:
            return self.sel
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port == 0x243B:
            self.sel = value
        elif port == 0x253B:
            self.nextreg(self.sel, value)
        elif port == 0x303B:
            p7 = (value & 63) << 1 | value >> 7
            self.pidx = p7 * 128
            if any(a[3] & 0x80 and ((a[3] & 63) << 1 | a[4] >> 6 & 1) == p7 for a in self.attr):
                self.bad.append('upload into pattern %d while a sprite shows it' % p7)
        elif port & 0xFF == 0x5B:
            self.pat[self.pidx & 0x3FFF] = value
            self.pidx += 1
            self.uploads += 1
        else:
            self.ports.append((port & 0xFF, value))

    def visible(self):
        return {n for n, a in enumerate(self.attr) if a[3] & 0x80}

    def layer(self):
        """{(x, y): ink 0-7, or 8 for the black body} in ULA pixels, inside the play window, higher sprites in front."""
        out = {}
        for n, a in enumerate(self.attr):
            if not a[3] & 0x80:
                continue
            if not a[3] & 0x40 or not a[4] & 0x80 or a[4] & 0x3F or a[2] & 0x0F:
                self.bad.append('sprite %d attributes %s' % (n, a))
                continue
            p = ((a[3] & 63) << 1 | a[4] >> 6 & 1) * 128
            x0, y0, ink = a[0] - 32, a[1] - 32, a[2] >> 4
            for i in range(128):
                b = self.pat[p + i]
                for k, v in ((0, b >> 4), (1, b & 15)):
                    if v:
                        x, y = x0 + 2 * (i & 7) + k, y0 + (i >> 3)
                        if 8 <= x <= 199 and 8 <= y <= 183:
                            out[(x, y)] = ink if v == 1 else 8 if v == 2 else 99
        return out


class _Out:
    """The original's tracer: its port writes, for the comparison."""

    def __init__(self):
        self.ports = []

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        self.ports.append((port & 0xFF, value))


# ------------------------------------------------------------------------------------------ what the hooks must do

class Model:
    """The hooks' bookkeeping, from the ORIGINAL's state at each site: the stamp log, which stamps become sprites, the
    map the repaint must see, the sprites and the row pass that switches each."""

    def __init__(self, patch):
        self.frames, self.solid = patch.frames, patch.solid
        self.log, self.top = [], LOGBASE
        self.prev, self.cur = [], 0
        self.cache = {}

    @staticmethod
    def word(m, a):
        return m[a] | m[a + 1] << 8

    @staticmethod
    def cells(e):
        return [e['map'] + 64 * r + 2 * c for r in range(e['rows']) for c in range(e['cols'])]

    def stamp(self, m):
        rows, cols = m[S_ROWS], m[S_COLS]
        n = rows * cols
        if len(self.log) >= LOGMAX or not rows or not cols or n > 20 or self.top + 10 + 4 * n >= LOGEND:
            return False
        e = dict(map=self.word(m, S_MAP), rows=rows, cols=cols, first=self.word(m, S_FIRST), save=self.word(m, S_SAVE),
                 at=self.top)
        e['under'] = [self.word(m, a) for a in self.cells(e)]
        self.top += 10 + 4 * n
        self.log.append(e)
        return True

    def unstamp(self, m):
        if not self.log:
            return None
        e = self.log[-1]
        if e['map'] == self.word(m, U_MAP) and e['save'] == self.word(m, U_SAVE):
            self.log.pop()
            self.top = e['at']
            return True
        self.reset()
        return False

    def reset(self):
        self.log, self.top = [], LOGBASE

    def compose(self, m, ret):
        """-> the plan for the repaint about to run on memory m, called from ret."""
        plan = dict(over=ret == GAMEOVER, figs=[], map={}, kinds=collections.Counter(), events=set())
        new = self.cur ^ 1
        wp = self.word(m, WINP)
        if not plan['over'] and self.log:
            mm = plan['map']

            def word(a):
                return mm.get(a, m[a]) | mm.get(a + 1, m[a + 1]) << 8

            def put(a, w):
                mm[a], mm[a + 1] = w & 255, w >> 8
            for e in reversed(self.log):
                cs = self.cells(e)
                e['new'] = [word(a) for a in cs]
                for a, w in zip(cs, e['under']):
                    put(a, w)
            nspr = 0
            for k, e in enumerate(self.log):
                kind, fig = self.classify(k, e, wp, nspr, len(plan['figs']), new)
                plan['kinds'][kind] += 1
                if fig:
                    nspr += len(fig['sprites'])
                    plan['figs'].append(fig)
                elif kind in ('ula', 'no sprites left'):
                    for a, w in zip(self.cells(e), e['new']):
                        put(a, w)
        for save, s0, cnt, trig in self.prev:
            row = next((f['trig'] for f in plan['figs'] if f['save'] == save), trig)
            plan['events'] |= {(row, s, False) for s in range(s0, s0 + cnt)}
        for f in plan['figs']:
            plan['events'] |= {(f['trig'], s, True) for s, _pid, _q in f['sprites']}
        return plan

    def classify(self, k, e, wp, nspr, nfig, new):
        if e['save'] and any(x['save'] == e['save'] for x in self.log[k + 1:]):
            return 'replaced by a later stamp', None
        t = e['first'] & 0x1FFF
        fr = self.frames.get(t)
        if fr is None or (fr[1], fr[2]) != (e['cols'], e['rows']):
            return 'ula', None
        d = (e['map'] - wp) // 2 + 4
        dy, dx = d // 32, d % 32 - 4
        if not (dx < 24 and dx + e['cols'] > 0 and -8 <= dy < 22 and dy + e['rows'] > 0):
            return 'outside the window', None
        sprites, n = [], nspr
        for q, pid in enumerate(fr[3]):
            if pid is not None:
                sprites.append((new * 64 + n, pid, q))
                n += 1
        if n > 64 or nfig >= FIGMAX:
            return 'no sprites left', None
        return 'sprites', dict(name=fr[0], tile=t, cols=e['cols'], rows=e['rows'], dx=dx, dy=dy, ink=e['first'] >> 13, k=k,
                               trig=min(21, max(0, dy + e['rows'] // 2)), save=e['save'], sprites=sprites)

    def commit(self, plan):
        self.prev = [(f['save'], f['sprites'][0][0] if f['sprites'] else 0, len(f['sprites']), f['trig'])
                     for f in plan['figs']]
        self.cur ^= 1

    def pixels(self, m, f):
        """The figure's own pixels from the live tiles, by the build's body rule: rows of 0 / 1 ink / 2 black."""
        n = f['cols'] * f['rows']
        a = TILES + 8 * f['tile']
        key = (f['tile'], f['cols'], f['rows'], bytes(m[a:a + 8 * n]))
        px = self.cache.get(key)
        if px is None:
            px = self.cache[key] = body(figure_bits(m, f['tile'], f['cols'], f['rows']), is_solid(self.solid, f['name']))
        return px

    def layer(self, m, plan):
        """-> ({(x, y): ink 0-7 or 8 black}, {(x, y): the log index of the figure in front})."""
        out, who = {}, {}
        for f in plan['figs']:
            px = self.pixels(m, f)
            x0, y0 = 8 + 8 * f['dx'], 8 + 8 * f['dy']
            for y, row in enumerate(px):
                if 8 <= y0 + y <= 183:
                    for x, v in enumerate(row):
                        if v and 8 <= x0 + x <= 199:
                            out[(x0 + x, y0 + y)] = f['ink'] if v == 1 else 8
                            who[(x0 + x, y0 + y)] = f['k']
        return out, who


def window(m, over):
    """{screen address: byte}: what the composer leaves in the 24 x 22 window from the map in m (over: {address:
    byte} on top of it). The decode the intake checked against every repaint of the recording."""
    def rd(a):
        v = over.get(a)
        return m[a] if v is None else v
    out = {}
    wp = rd(WINP) | rd(WINP + 1) << 8
    for r in range(1, 23):
        base = 0x4000 | (r & 0x18) << 8 | (r & 7) << 5
        for c in range(1, 25):
            a = wp + 64 * (r - 1) + 2 * (c - 1)
            w = rd(a) | rd(a + 1) << 8
            t = (TILES + (w << 3 & 0xFFFF)) & 0xFFFF
            for y in range(8):
                out[base + c + (y << 8)] = rd(t + y)
            out[0x5800 + r * 32 + c] = w >> 13 | 0x40
    return out


# ------------------------------------------------------------------------------------------ the differential test

LIMIT = 400000                                  # instructions: a repaint is 61,000
DEAD = 96                                       # bytes below SP both machines may leave differing (dead stack)
EVENTS = frozenset((STAMP, UNSTAMP, COMPOSE, BUILD, CLEAR))
PLURAL = {'stamp': 'stamps', 'un-stamp': 'un-stamps', 'repaint': 'repaints', 'map build': 'map builds',
          'map clear': 'map clears', 'start': 'starts'}


def _sim():
    from .dizzy6 import _rw_simulator
    return _rw_simulator()


def _run(sim, stop, limit=LIMIT):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return -1
    return n


def _runp(sim, stop, ns, irq=None, limit=LIMIT, marks=None):
    """The patched machine to stop: the row passes counted at 0x63DB, the lowest SP kept, one interrupt taken
    before instruction number irq. marks: a list that gets (instruction number, slot 1 page, slot 3 page) at each
    change of the two."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n, low, last = 0, R[12], (0xFF, GAMEPG3)
    while True:
        pc = R[24]
        if pc == stop:
            ns.low = low
            return n
        if pc == ROWEND:
            ns.row += 1
        if n == irq:
            ns.irq_at = (pc, ns.nr[0x51], ns.nr[0x53], bool(R[26]) and sim.accept_interrupt(R, mem, 0))
        if marks is not None and (ns.nr[0x51], ns.nr[0x53]) != last:
            last = (ns.nr[0x51], ns.nr[0x53])
            marks.append((n,) + last)
        ops[mem[R[24]]]()
        n += 1
        if R[12] < low:
            low = R[12]
        if n > limit:
            ns.low = low
            return -1


def cell_addr(r, c):
    """Window row 0-21, column 0-23 -> (screen address of its top pixel row, attribute address)."""
    r, c = r + 1, c + 1
    return 0x4000 | (r & 0x18) << 8 | (r & 7) << 5 | c, 0x5800 + r * 32 + c


class Check:
    """Both machines at every site, each from the original's state there; the patched machine's own state (the hook
    page, the sprites) and the model carried from one site to the next."""

    def __init__(self, patch, c=None, ex=None):
        self.patch = patch
        self.c = collections.Counter() if c is None else c
        self.ex = collections.defaultdict(list) if ex is None else ex
        self.frame = 0
        self.skip = [(a, len(new)) for a, old, new in patch.sites]
        self.upd = self.maxupd = 0
        self.trace = self.marks = None          # unit tests: the repaints seen; where the hooks page
        self.n = 0
        self.reset()

    def reset(self):
        self.ns = Next(self.patch)
        self.model = Model(self.patch)

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 4:
            self.ex[k].append((self.frame,) + tuple(info))

    def save(self, mem, R):
        """A unit-test state: the game's, the hook page's run-time bytes, the sprites, the model."""
        import copy
        ns, m = self.ns, self.model
        return dict(R=list(R), mem=bytes(mem), run=[bytes(ns.page[a - 0x2000:b - 0x2000]) for a, b in RUNTIME],
                    attr=[list(a) for a in ns.attr], pat=bytes(ns.pat), log=copy.deepcopy(m.log), top=m.top,
                    prev=list(m.prev), cur=m.cur)

    def load(self, st):
        """Only the run-time byte ranges go back: the code and the tables stay this patch's own."""
        import copy
        self.reset()
        ns, m = self.ns, self.model
        for (a, b), v in zip(RUNTIME, st['run']):
            ns.page[a - 0x2000:b - 0x2000] = v
        ns.attr = [list(a) for a in st['attr']]
        ns.pat[:] = st['pat']
        m.log, m.top, m.prev, m.cur = copy.deepcopy(st['log']), st['top'], list(st['prev']), st['cur']

    def site(self, pc, mem, R, irq=None, cmp=None, late=False):
        """The site at pc, entered with memory mem and registers R. irq: both machines take one interrupt, the
        original before the site (late: after it, at the resume address), the patched one before its instruction
        number irq (R is then not compared)."""
        from .simpool import machine
        patch, ns, model, c = self.patch, self.ns, self.model, self.c
        kind = SITES[pc][3]
        c[PLURAL[kind]] += 1
        base = bytearray(mem)
        for a, old, new in patch.sites:
            if base[a:a + len(old)] != old:
                self.fail('the game changed a patch site or the trampoline bytes', ('%04X' % a,))
                return None
        sp0 = R[12]
        ret = base[sp0] | base[(sp0 + 1) & 0xFFFF] << 8
        stop = SITES[pc][2] or ret
        Sim = _sim()
        so = machine(Sim, base, list(R), 'o', copy=True)
        out = _Out()
        so.set_tracer(out)
        if irq is not None and R[26] and not late:
            so.accept_interrupt(so.registers, so.memory, 0)
        if _run(so, stop) < 0:
            self.fail('%s: the original did not reach its end' % kind)
            return None
        if irq is not None and late and so.registers[26]:
            so.accept_interrupt(so.registers, so.memory, 0)
            if _run(so, stop) < 0:
                self.fail('%s: the original\'s interrupt did not return' % kind)
                return None
        plan = None
        if pc == STAMP:
            c['stamps logged' if model.stamp(base) else 'stamps not logged (they stay on the ULA)'] += 1
        elif pc == UNSTAMP:
            r = model.unstamp(base)
            if r is not True:
                c['un-stamps with an empty log' if r is None else 'un-stamps out of order (the log is dropped)'] += 1
        elif pc == COMPOSE:
            plan = model.compose(base, ret)
        else:
            model.reset()
        tiles = bytes(base[TILES:MAP]) if plan and plan['map'] else None
        for a, old, new in patch.sites:
            base[a:a + len(new)] = new
        sp = machine(Sim, base, list(R), 'p', copy=True)
        ns.attach(sp)
        ns.row, ns.log, ns.ports, ns.irq_at = 0, [], [], None
        speed, up0, t0 = ns.nr[7], ns.uploads, dict(ns.t)
        try:
            n = self.n = _runp(sp, stop, ns, irq, marks=self.marks)
        except Exception as x:                  # a broken hook running away (a negative control)
            n = -1
            self.fail('%s: the hook crashed' % kind, (str(x)[:80],))
        ns.detach()
        if n < 0:
            self.fail('%s: the hook did not reach the end' % kind)
            ns.nr[0x51], ns.nr[0x53], ns.bad = 0xFF, GAMEPG3, []
            if plan:
                model.commit(plan)
            return None
        Ro, Rp, mo, mp = so.registers, sp.registers, so.memory, sp.memory
        if cmp is None:
            from .hooklib import CMP as NO_R
            cmp = CMP if irq is None else NO_R
        d = [(i, Ro[i], Rp[i]) for i in cmp if Ro[i] != Rp[i]]
        if d:
            self.fail('%s: registers differ (index, original, patched)' % kind, (d[:4],))
        if ns.nr[7] != speed:
            self.fail('%s: speed not restored' % kind, (speed, ns.nr[7]))
            ns.nr[7] = speed
        if ns.nr[0x51] != 0xFF or ns.nr[0x53] != GAMEPG3:
            self.fail('%s: a page left mapped' % kind, (ns.nr[0x51], ns.nr[0x53]))
            ns.nr[0x51], ns.nr[0x53] = 0xFF, GAMEPG3
        if ns.bad:
            self.fail('%s: %s' % (kind, ns.bad[0]))
            ns.bad = []
        c['deepest stack use below a site\'s SP (bytes)'] = max(c['deepest stack use below a site\'s SP (bytes)'],
                                                             (START_SP if pc == START_PC else sp0) - ns.low)
        if out.ports != ns.ports:
            self.fail('%s: port writes differ' % kind, (out.ports[:3], ns.ports[:3]))
        if pc != COMPOSE and ns.log:
            self.fail('%s: a sprite was written outside a repaint' % kind, (ns.log[:3],))
        pg = ns.page
        if pg[VARS - 0x2000] != len(model.log) or pg[VARS + 1 - 0x2000] | pg[VARS + 2 - 0x2000] << 8 != model.top:
            self.fail('%s: the stamp log is not the model\'s' % kind, (pg[VARS - 0x2000], len(model.log)))
        if plan is not None:
            self.repaint(plan, tiles, base, mo, ret)
            model.commit(plan)
        top = Rp[12]
        for a, k in self.skip:
            mp[a:a + k] = mo[a:a + k]
        lo = max(0, min(top, Ro[12]) - DEAD)
        mp[lo:top] = mo[lo:top]
        if pc == START_PC and irq is not None:  # the stack the game leaves behind: the interrupt's own pushes
            mp[sp0 - DEAD:sp0] = mo[sp0 - DEAD:sp0]
        if mp != mo:
            bad = [a for a in range(65536) if mp[a] != mo[a]]
            self.fail('%s: memory differs' % kind, (len(bad), ['%04X' % a for a in bad[:6]]))
        if irq is None:
            to = Ro[25] - R[25]
            slow = sum(v - t0.get(k, 0) for k, v in ns.t.items() if k != 3) - to
            fast = ns.t[3] - t0.get(3, 0)
            c['hook T at the game\'s clock'] += slow
            c['hook T at 28 MHz'] += fast
            c['pattern bytes uploaded'] += ns.uploads - up0
            self.upd += slow + fast // 8
            if pc == COMPOSE:
                self.maxupd, self.upd = max(self.maxupd, self.upd), 0
        return plan

    def repaint(self, plan, tiles, base, mo, ret):
        """After a repaint: the sprites against the model and against the original's own screen; then the
        original's screen with the cells the plan changed, as the patched machine must show it (into mo)."""
        ns, model, c = self.ns, self.model, self.c
        got = ns.layer()
        want, who = model.layer(base, plan)
        shown = {s for f in plan['figs'] for s, _p, _q in f['sprites']}
        if ns.visible() != shown:
            self.fail('repaint: the sprites shown are not the figures\'', (sorted(ns.visible() ^ shown)[:6],))
        if got != want:
            d = [p for p in set(got) | set(want) if got.get(p) != want.get(p)]
            self.fail('repaint: sprite pixels differ from the figures\'', (len(d), sorted(d)[:3]))
        else:
            c['sprite pixels compared'] += len(got)
        ev = set(ns.log)
        if ev != plan['events'] or len(ev) != len(ns.log):
            self.fail('repaint: a sprite switched in the wrong row pass (pass, sprite, shown)',
                      (sorted(ev ^ plan['events'])[:4],))
        hid = set()
        for row, s, on in ns.log:
            if on and row in hid:
                self.fail('repaint: a row pass showed a sprite after hiding one')
                break
            if not on:
                hid.add(row)
        c['sprite switches'] += len(ns.log)
        c['figures shown as sprites'] += len(plan['figs'])
        c['most sprites at once'] = max(c['most sprites at once'], len(shown))
        for k, v in plan['kinds'].items():
            c['stamps at a repaint: %s' % k] += v
        key = {0x790D: 'play', 0x7AD4: 'level end, Fred at the hatch', 0x7B16: 'level end, Fred outside',
               0x7BBE: 'death colour cycle', GAMEOVER: 'game over'}.get(ret, 'from %04X' % ret)
        c['repaints: %s' % key] += 1
        if self.trace is not None:
            self.trace.append((ret, [(f['name'], f['ink'], f['dx'], f['dy']) for f in plan['figs']],
                               len(ns.visible()), dict(plan['kinds'])))
        ents = model.log
        for k, e in enumerate(ents):            # a figure kept on the ULA in front of a sprite figure: shown behind it
            if any(f['k'] < k for f in plan['figs']) and not any(f['k'] == k for f in plan['figs']) and \
                    (e['first'] & 0x1FFF) not in model.frames and not plan['over']:
                cs = set(model.cells(e))
                for f in plan['figs']:
                    if f['k'] < k and cs & set(model.cells(ents[f['k']])):
                        c['a ULA figure over a sprite figure (the sprite shows in front)'] += 1
        if not plan['map']:
            return
        wp = base[WINP] | base[WINP + 1] << 8
        mm = plan['map']
        for ca in sorted({a & 0xFFFE for a in mm}):
            wo = base[ca] | base[ca + 1] << 8
            wn = mm[ca] | mm[ca + 1] << 8
            r, col = divmod((ca - wp) // 2, 32)
            if wo == wn or not (0 <= r < 22 and col < 24):
                continue
            scr, at = cell_addr(r, col)
            ink = mo[at] & 7
            for y in range(8):                  # what the original shows in a cell taken off the ULA is on a sprite
                b = mo[scr + (y << 8)]
                if b:
                    for x in range(8):
                        if b & (0x80 >> x):
                            p = (8 * col + 8 + x, 8 * r + 8 + y)
                            g = got.get(p)
                            if g == ink:
                                c['original figure pixels found on a sprite, same colour'] += 1
                            elif g == 8 and who.get(p, -1) > self.owner(ents, base, ca, wo):
                                c['original figure pixels under a later figure\'s black edge'] += 1
                            else:
                                self.fail('repaint: a figure pixel the original shows is not on a sprite',
                                          (p, ink, g))
            t = (wn << 3 & 0xFFFF)
            for y in range(8):
                mo[scr + (y << 8)] = tiles[t + y] if t + y < len(tiles) else base[(TILES + t + y) & 0xFFFF]
            mo[at] = wn >> 13 | 0x40
            c['window cells taken off the ULA'] += 1

    @staticmethod
    def owner(ents, base, ca, wo):
        """The log index of the stamp whose word the original's map holds in cell ca."""
        k = -1
        for i, e in enumerate(ents):
            cs = Model.cells(e)
            if ca in cs and (e['first'] + cs.index(ca)) & 0xFFFF == wo:
                k = i
        return k


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the recording on the original; at every site both machines from the replay's state. -> (Counter,
    examples[, unit-test states])."""
    from .simrun import play_rzx
    chk = Check(patch)
    c = chk.c
    states = []
    inter = frozenset(INTERIORS)

    class H:
        rows = None
        seq = 0

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            chk.reset()
            c['segments'] += 1

        def on_frame(h, n):
            chk.frame = n
            if progress and n % 1000 == 0:
                progress(n, c)

        def on_desync(h, f, msg):
            chk.fail('replay desynchronised', (f, str(msg)[:60]))

        def before(h, pc):
            if pc in EVENTS:
                if pc == COMPOSE:
                    if h.rows not in (None, 22):
                        chk.fail('a repaint of %d rows' % h.rows)
                    h.rows = 0
                    if collect and len(states) < collect and c['repaints'] % 37 == 5 and \
                            h.mem[h.R[12]] | h.mem[h.R[12] + 1] << 8 == 0x790D:
                        states.append(chk.save(h.mem, h.R))
                chk.site(pc, h.mem, h.R)
            elif pc == ROWEND:
                c['row ends'] += 1
                if h.rows is not None:
                    h.rows += 1
            elif pc == SEQUEL:
                h.seq += 1
            elif pc == START_PC:                # only a recording made from the tape's start would: none exists
                c['the recording runs the game\'s first instruction: the start hook is unit-tested only!'] += 1
            elif pc in inter:
                c['jump into a patched instruction!'] += 1

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    if h.seq != c['row ends']:
        c['jump into a patched instruction!'] += abs(h.seq - c['row ends'])
    c['most hook time in one update (T at 3.5 MHz)'] = chk.maxupd
    return (c, dict(chk.ex), states) if collect else (c, dict(chk.ex))


# ------------------------------------------------------------------------------------------ unit tests

DEATH, DEATH_WAIT, DEATH_END = 0x7BA2, 0x7C0B, 0x7C19      # the death routine, its pause, the way to the menu
SCRATCH, BUFS, SCRATCH_END = 0xD240, 0xD7C0, 0xDD80     # free RAM in play: the unit tests' code and save buffers


def drive(chk, mem, R, stops, limit=9000000):
    """The original from (mem, R), no interrupts, no keys, both machines at every site it reaches, to a PC in
    stops. A forced call: nothing here is play. -> the PC reached (None: the limit)."""
    from skoolkit.simulator import Simulator
    from .simpool import machine
    s = machine(Simulator, bytearray(mem), list(R), 'c', copy=True)
    s.set_tracer(_Out())
    RR, ops, mm = s.registers, s.opcodes, s.memory
    for _ in range(limit):
        pc = RR[24]
        if pc in stops:
            return pc
        if pc in EVENTS:
            chk.site(pc, mm, RR)
        ops[mm[pc]]()
    return None


def setup_problems(patch):
    """The start-up code's NextReg writes against the list the build needs. -> problems."""
    from .z80n import install
    Sim = _sim()
    m = bytearray(65536)
    m[0xD000:0xD000 + len(patch.stub_extra)] = patch.stub_extra
    m[0xFF00:0xFF02] = b'\x00\x80'
    sim = Sim(m, {'PC': 0xD000, 'SP': 0xFF00})
    got = []
    install(sim, lambda r, v: got.append((r, v)))
    if _run(sim, 0x8000, 20000) < 0:
        return ['the start-up code does not return']
    want = [(0x43, 0x20)]
    for k in range(8):
        want += [(0x40, 16 * k + 1), (0x41, PALETTE[k]), (0x41, 0)]
    want += [(0x4B, 0), (0x1C, 2), (0x19, 8), (0x19, 199), (0x19, 8), (0x19, 183)]
    for n in range(128):
        want += [(0x34, n), (0x38, 0)]
    want += [(0x15, 1)]
    return [] if got == want else ['NextReg writes differ at %d: %s' % (
        next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want))), got[:3])]


def _stub(st, code):
    """The state with the test's code at SCRATCH (free RAM), entered there. -> (mem, R, end address) or None."""
    m = bytearray(st['mem'])
    if any(m[SCRATCH:SCRATCH_END]) or len(code) > BUFS - SCRATCH:
        return None
    m[SCRATCH:SCRATCH + len(code)] = code
    R = list(st['R'])
    R[24] = SCRATCH
    return m, R, SCRATCH + len(code)


def _w(v):
    return bytes((v & 255, v >> 8))


def _many_stamps(st, n, rows, cols, first, r, c):
    """n stamps of one figure, each with its own save buffer, a repaint, the un-stamps in reverse, a repaint."""
    m = st['mem']
    pos = (m[WINP] | m[WINP + 1] << 8) + 64 * r + 2 * c
    code = bytes((0x3E, rows, 0x32)) + _w(S_ROWS) + bytes((0x3E, cols, 0x32)) + _w(S_COLS)
    code += bytes((0x3E, 64 - 2 * cols, 0x32)) + _w(0x642E)                 # the stamp's row stride
    code += b'\x21' + _w(first) + b'\x22' + _w(S_FIRST) + b'\x21' + _w(pos) + b'\x22' + _w(S_MAP)
    buf, size = BUFS, 2 * rows * cols
    if n * size > SCRATCH_END - BUFS:
        return None
    for i in range(n):
        code += b'\x21' + _w(first) + b'\x22' + _w(S_FIRST)                  # the stamp counts it up: set it again
        code += b'\x21' + _w(buf + size * i) + b'\x22' + _w(S_SAVE) + b'\xCD' + _w(STAMP)
    code += b'\xCD' + _w(COMPOSE)
    for i in reversed(range(n)):
        code += b'\x21' + _w(pos) + b'\x22' + _w(U_MAP) + b'\x21' + _w(buf + size * i) + b'\x22' + _w(U_SAVE)
        code += b'\xCD' + _w(UNSTAMP)
    code += b'\xCD' + _w(COMPOSE)
    return _stub(st, code)


def unit_tests(patch, states, per=3):
    """Paths the recording never takes, from states it reached (each a repaint about to start in play). Every case
    runs both machines at every site, as verify does. Forced calls and made-up stamps: none of it is play.
    -> Counter; failures end in '!'."""
    from . import hooklib
    c = collections.Counter()

    def done(name, chk, extra=()):
        bad = sorted(k for k in chk.c if k.endswith('!')) + list(extra)
        c[name + (' FAIL!' if bad else ' ok')] += 1
        if bad and c['  examples'] < 8:
            c['  examples'] += 1
            c['  %s: %s %s' % (name, bad[:2], str(dict(chk.ex))[:200])] += 1
        for k in ('deepest stack use below a site\'s SP (bytes)',):
            c[k] = max(c[k], chk.c[k])
        return chk

    def fresh(st, speed=0):
        chk = Check(patch)
        chk.load(st)
        chk.ns.nr[7] = speed
        return chk

    bad = setup_problems(patch)
    c['start-up code' + (' FAIL!' if bad else ' ok')] += 1
    if bad:
        c['  start-up code: %s' % bad[0][:160]] += 1
    start_cases(patch, c, done)
    states = list(states)[:per]
    if not states:
        c['no state to run the unit tests from FAIL!'] += 1
        return c
    forced = (STAMP, UNSTAMP, COMPOSE, BUILD, CLEAR)
    for n, st in enumerate(states):
        def at(pc):
            R = list(st['R'])
            R[24] = pc
            return R

        # every site entered at every clock: the speed comes back, the result does not depend on it
        def run(pc, clock):
            chk = fresh(st, clock)
            chk.site(pc, st['mem'], at(pc))
            done('%s at %s' % (SITES[pc][3], ('3.5', '7', '14', '28')[clock] + ' MHz'), chk)
            return chk.ns.nr[7], (bytes(chk.ns.page), chk.ns.attr, bytes(chk.ns.pat))
        cs, _rows = hooklib.every_site(forced, run)
        for k, v in cs.items():
            c['every site at every clock: %s' % k] += v

        # an interrupt inside a hook: the ROM handler runs with the hook page (and a pattern page) mapped
        for pc in (STAMP, UNSTAMP, COMPOSE, BUILD):
            chk = fresh(st)
            chk.marks = []
            chk.site(pc, st['mem'], at(pc))
            marks, total = chk.marks, chk.n
            pts = [k + d for k, s1, s3 in marks[:10] for d in (1, 2, 9)]
            pts += [k + d for k, s1, s3 in marks if s3 != GAMEPG3 for d in (1, 40)][:6]
            pts += [0, 1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 610, 987, 1597]
            for k in sorted({k for k in pts if 0 <= k < total}):
                chk = fresh(st)
                chk.site(pc, st['mem'], at(pc), irq=k)
                where = chk.ns.irq_at
                extra = [] if where and where[3] else ['the interrupt was not taken']
                done('interrupt inside the %s hook' % SITES[pc][3], chk, extra)
                if where:
                    c['interrupts taken with the hook page mapped'] += where[1] == HOOKPG
                    c['interrupts taken with a pattern page at slot 3'] += where[2] != GAMEPG3

        # the repaints that end with no sprite figure hide every sprite on show (hooklib.hide_cases)
        def hide(pc, state, speed):
            chk = fresh(state, speed)
            m = bytearray(state['mem'])
            sp = state['R'][12]
            m[sp:sp + 2] = _w(GAMEOVER)
            before = len(chk.ns.visible())
            chk.site(COMPOSE, m, list(state['R']))
            fl = sorted(k for k in chk.c if k.endswith('!'))
            c['sprites on show before a game-over repaint'] += before
            return fl, chk.ns.visible()
    cs = hooklib.hide_cases(states, {COMPOSE: 'game-over repaint'}, hide, per_site=per)
    c.update(cs)

    for n, st in enumerate(states):
        # death, forced: Fred's colour cycle (one Fred sprite, inks 5..0), the other figures as they stood, then
        # the tombstone and "SE ACABO" with every figure on the ULA and no sprite left
        chk = fresh(st)
        chk.trace = []
        R = list(st['R'])
        R[24], R[12] = DEATH, R[12] + 2
        shown0 = None
        end = drive(chk, st['mem'], R, {DEATH_WAIT})
        tr = chk.trace
        extra = []
        cyc = [t for t in tr if t[0] == 0x7BBE]
        over = [t for t in tr if t[0] == GAMEOVER]
        if end != DEATH_WAIT or len(cyc) != 6 or len(over) != 1 or len(tr) != 7:
            extra.append('death ran %d + %d repaints, ended at %s' % (len(cyc), len(over), end))
        else:
            freds = [[f for f in t[1] if f[0] == 'fred'] for t in cyc]
            if [len(f) for f in freds] != [1] * 6 or [f[0][1] for f in freds] != [5, 4, 3, 2, 1, 0]:
                extra.append('Fred in the colour cycle: %s' % [[x[1] for x in f] for f in freds])
            others = [sorted(f for f in t[1] if f[0] != 'fred') for t in cyc]
            if any(o != others[0] for o in others):
                extra.append('another figure moved or went during the colour cycle')
            c['figures beside Fred kept through the death cycle'] += len(others[0])
            if over[0][1] or over[0][2] or chk.ns.visible():
                extra.append('a sprite on the game-over screen: %s' % sorted(chk.ns.visible())[:4])
        done('death and game over, forced call', chk, extra)
        if n == 0 and not extra:                # on through the pause to the menu's door: still no sprite
            chk.trace = []
            R2 = list(st['R'])
            R2[24], R2[12] = DEATH, R[12]
            end = drive(chk, st['mem'], R2, {DEATH_END})
            done('no sprite before the menu, forced call', chk,
                 [] if end == DEATH_END and not chk.ns.visible() else ['ended at %s, sprites %s' % (
                     end, sorted(chk.ns.visible())[:4])])

        # an un-stamp that is not the newest stamp: the log goes, the next repaint shows no sprite
        t = _stub(st, b'\xCD' + _w(UNSTAMP) + b'\xCD' + _w(COMPOSE))
        if t is None:
            c['unit tests skipped: no free RAM at 0xD240'] += 1
            continue
        chk = fresh(st)
        had = len(chk.model.log)
        end = drive(chk, t[0], t[1], {t[2]})
        ok = end == t[2] and not chk.ns.visible() and (not had or chk.c['un-stamps out of order (the log is dropped)'])
        done('un-stamp out of order, forced call', chk, [] if ok else ['log %d, sprites %d' % (had, len(chk.ns.visible()))])

        # more stamps than the log, the sprites or the figure list hold: the rest stay on the ULA
        for name, args, want in (('45 Fred-size stamps (64 sprites, 40 log entries)', (45, 4, 4, 0xC0A0, 8, 10), 16),
                                 ('45 rat-size stamps (32 figures)', (45, 1, 2, 0x6140, 12, 6), 32),
                                 ('36 hatch-size stamps (the log\'s space runs out at 33)', (36, 5, 4, 0xC2D2, 2, 2), 0),
                                 ('a stamp of more than 20 cells', (2, 5, 5, 0xC0A0, 3, 3), 0)):
            t = _many_stamps(st, *args)
            if t is None:
                c['unit tests skipped: no free RAM at 0xD240'] += 1
                continue
            chk = fresh(st)
            chk.model.reset()                   # the test's own stamps only
            chk.ns.page[VARS - 0x2000] = 0
            chk.ns.page[VARS + 1 - 0x2000:VARS + 3 - 0x2000] = _w(LOGBASE)
            chk.trace = []
            end = drive(chk, t[0], t[1], {t[2]})
            got = len(chk.trace[0][1]) if chk.trace else -1
            ok = end == t[2] and got == want and len(chk.trace) == 2 and not chk.ns.visible()
            done(name, chk, [] if ok else ['%d figures as sprites, expected %d; ended at %s' % (got, want, end)])
    return c


def start_cases(patch, c, done):
    """The game's first instruction, from the tape's start state as the Next has it there: the register block's RAM
    page at slot 1, Sinclair's ROM (the alt image) below it. Both machines; then one interrupt before each instruction
    of the hook (the original takes its own before the instruction, or after it once the hook has set SP). No
    recording runs this instruction: forced, not play."""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import from_snapshot
    from skoolkit.snapshot import Snapshot
    from . import z80tonex as zt
    z80 = getattr(patch, 'z80', None)
    if z80 is None:
        c['start hook: no start state to test it from FAIL!'] += 1
        return
    sim = from_snapshot(Simulator, Snapshot.get(str(z80)))
    mem, R = bytes(sim.memory[0:65536]), list(sim.registers)
    regs = zt.build_tail(zt.Z80Snapshot(str(z80)), 0x8000, patch.slot1, True, True)[3]
    if bytes(mem[0:0x4000]) != zt.rom48() or R[24] != START_PC:
        c['start hook: the start state is not the tape\'s FAIL!'] += 1
        return

    def fresh(clock=0):
        chk = Check(patch)
        chk.ns.nr[7], chk.ns.nr[0x51] = clock, ROMPG
        chk.ns.rompage[REGS - 0x2000:REGS - 0x2000 + len(regs)] = regs
        return chk
    n, seen = 0, set()
    for clock in range(4):
        chk = fresh(clock)
        chk.site(START_PC, mem, R)
        n = max(n, chk.n)
        seen.add((bytes(chk.ns.page), bytes(chk.ns.rompage)))
        done('start at %s MHz' % ('3.5', '7', '14', '28')[clock], chk,
             [] if chk.ns.nr[0x51] == 0xFF and chk.ns.nr[7] == clock else ['slot 1 or the speed not as it must be'])
    if len(seen) != 1:
        c['start hook: the result depends on the clock FAIL!'] += 1
    for k in range(n):
        chk = fresh()
        chk.site(START_PC, mem, R, irq=k, late=k >= 2)
        where = chk.ns.irq_at
        done('interrupt inside the start hook', chk, [] if where and where[3] else ['the interrupt was not taken'])
        if where:
            c['interrupts taken with the register block\'s page at slot 1'] += where[1] == ROMPG
            c['interrupts taken with the hook page mapped'] += where[1] == HOOKPG


def _broken(patch, sym, new, off=0):
    """The patch with new bytes at a symbol: a hook-page one, or a trampoline one."""
    import copy
    q = copy.copy(patch)
    a = patch.syms[sym] + off
    if a >= TRAMP:
        t = bytearray(patch.tramp)
        t[a - TRAMP:a - TRAMP + len(new)] = new
        q.tramp = bytes(t)
        q.set_sites()
    else:
        code = bytearray(patch.code)
        code[a - 0x2000:a - 0x2000 + len(new)] = new
        q.code = bytes(code)
        q.set_page(q.code)
    return q


def negative_patches(patch):
    import copy
    no_site = copy.copy(patch)
    no_site.sites = [s for s in patch.sites if s[0] != STAMP]
    d_end = patch.code[patch.syms['neg_r'] - 1 - 0x2000]
    t0 = patch.syms['t_start'] - TRAMP           # its way out: NEXTREG 0x51,0xFF
    rom_back = patch.tramp.index(b'\xED\x91\x51\xFF', t0) + 3 - t0
    return [('the last hook of a repaint leaves the CPU at 28 MHz', _broken(patch, 'neg_spd', b'\0\0\0', -4)),
            ('R one out after a repaint', _broken(patch, 'neg_r', bytes([(d_end + 1) & 127]), -1)),
            ('the stamps are not put back after the repaint', _broken(patch, 'neg_back', b'\0\0\0')),
            ('the row passes after the first never run', _broken(patch, 'neg_row', b'\0\0\0')),
            ('figures switched at their top row', _broken(patch, 'neg_trig', b'\xAF\x00', -2)),
            ('the ink is lost', _broken(patch, 'neg_ink', b'\0\0\0')),
            ('old sprites are never hidden', _broken(patch, 'neg_hide', b'\0\0\0\0')),
            ('the game-over repaint shows sprites', _broken(patch, 'neg_over', b'\0')),
            ('the stamp site is not applied', no_site),
            ('the start hook leaves the register block\'s page at slot 1', _broken(patch, 't_start', bytes([ROMPG]),
                                                                                 rom_back))]


# ------------------------------------------------------------------------------------------ build, run, package

POK = 'NInfinite energy\nZ  8 %d %d %d\nY\n' % (ENERGY[0], ENERGY[2], ENERGY[1])


def solid_option():
    """The body option (Decisions 7): $NEXCLASH_FRED_SOLID = all (default) | none | names of the solid figures,
    comma-separated (fred, rat, drop, ghost, mummy, vampire, chameleon, skeleton, arm, bullet, puff, pickup)."""
    v = os.environ.get('NEXCLASH_FRED_SOLID', 'all').strip().lower()
    if v in ('', 'all', 'solid'):
        return True
    if v in ('none', 'see-through'):
        return False
    names = frozenset(x.strip() for x in v.split(','))
    if names - {f[0] for f in FIGS}:
        raise ValueError('NEXCLASH_FRED_SOLID: no figure called %s' % ', '.join(sorted(names - {f[0] for f in FIGS})))
    return names


def build(z80, out, name, say=print, solid=True):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok = True
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True, keep_printer_buffer=True)
    bad = [x for n in (False, True) for x in check(plain, z80, None, (conv[1], conv[1] + len(conv[2])), nexload=n)]
    ok &= not bad
    say('Plain     : %s  pre-automap MD5 %s  boot %s (with and without NEXLOAD; tail 0x%04X, RAM the game never loads '
        'or uses)' % (
        os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200], conv[1]))
    patch = FredPatch(memory_of(z80), solid=solid)
    patch.z80 = str(z80)                        # the start hook's unit test runs from it
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    tail = (conv[1], conv[1] + len(conv[2]))
    bad = [x for n in (False, True) for x in check(spr, z80, patch, tail, nexload=n)]
    # the ROM the game reads must be the build's, whatever the Next's own is: boot over one that differs in every byte
    other = bytes(b ^ 0xFF for b in zt.rom48())
    bad += [('over a system ROM that differs in every byte',) + tuple(x)
            for x in check(spr, z80, patch, tail, nexload=True, sysrom=other)]
    ok &= not bad
    say('Sprites   : %s  pre-automap MD5 %s  boot %s (%d patterns in pages %d-%d, %s; hooks %d bytes in page %d, trampolines '
        '0x%04X-0x%04X, tail 0x%04X; alt ROM image 1 = Sinclair\'s ROM whole, also when booted over a system ROM '
        'that differs in every byte; register block in page %d)' % (
            os.path.basename(spr), md5(spr), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200], patch.npat,
            PATPG0, PATPG0 + 2, 'solid' if solid is True else 'see-through' if solid is False else
            'solid: ' + ', '.join(sorted(solid)), len(patch.code), HOOKPG, TRAMP, TRAMP + len(patch.tramp) - 1, conv[1],
            ROMPG))
    return ok, patch


def recording_note(z80, rzx_path):
    """Where the recording's own snapshot and the build's start state differ in the bytes the tape loads."""
    from skoolkit.rzxplay import parse_rzx
    from skoolkit.snapshot import Snapshot
    snap = next((b.obj for b in parse_rzx(rzx_path) if isinstance(b.obj, Snapshot)), None)
    if snap is None:
        return 'the recording holds no snapshot'
    a, b = memory_of(z80), bytes(snap.memory[0:65536])
    d = [x for x in range(0x5D38, TRAMP) if a[x] != b[x]]
    if a[ENERGY[0]] == ENERGY[1] and b[ENERGY[0]] == ENERGY[2]:
        rest = [x for x in d if x != ENERGY[0]]
        return ('the recording was MADE WITH INFINITE ENERGY (its snapshot has %04X = %02X, the tape and this build '
                '%02X) and is replayed so; %d other bytes of 5D38-%04X differ (%s: variables the menu wrote)' % (
                    ENERGY[0], ENERGY[2], ENERGY[1], len(rest), TRAMP - 1,
                    ', '.join('%04X' % x for x in rest[:12])))
    return '%d bytes of 5D38-%04X differ between the recording\'s snapshot and this build' % (len(d), TRAMP - 1)


def auto(a, z80, name, out, say):
    a.tape_packager = package_tape
    solid = solid_option()
    say('Game      : %s' % name)
    say('Engine    : fred (cell-map stamps 6409 / 64F1 logged; repaint 6391 shows the figures as sprites, each '
        'switched at its middle row; hatch, "Fred outside", tombstone and the game-over screen stay on the ULA; '
        'the game reads the ROM as random data: the sprite build gives it Sinclair\'s, the plain one runs on the '
        'Next\'s own)')
    ok, patch = build(z80, out, name, say, solid)
    a.nxcr_features = features(patch)
    quick = getattr(a, 'quick', None)
    rzxs = list(getattr(a, 'rzx', None) or [])
    for r in rzxs:
        note = recording_note(z80, r)
        say('Recording : %s: %s' % (os.path.basename(r), note))
        poked = ' (RECORDED WITH INFINITE ENERGY and replayed with it: no energy loss, death or game over in it)' \
            if 'INFINITE ENERGY' in note else ''

        def progress(n, c):
            if n % 10000 == 0:
                print('  frame %d: %d repaints, %d failures' % (n, c['repaints'], sum(
                    v for k, v in c.items() if k.endswith('!'))), flush=True)
        c, ex, states = verify(patch, r, stop=quick, collect=6, progress=progress)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figures shown as sprites'] or not c['sprite pixels compared']:
            fails['no repaint with a sprite figure reached: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        negs = negative_patches(patch)
        outcomes = {}
        for control, broken in negs:
            if fails or not states:
                outcomes[control] = None
                continue
            replay, _, _ = verify(broken, r, stop=min(quick or 600, 600))
            caught = any(k.endswith('!') and v for k, v in replay.items())
            if not caught:
                forced = unit_tests(broken, states[:1], per=1)
                caught = any(k.endswith('!') and v for k, v in forced.items())
            outcomes[control] = caught
        controls = runchecks.negatives(runchecks.RUN, outcomes, name='Fred negative controls')
        if controls['status'] != 'pass':
            fails['negative controls: ' + controls['why']] = 1
        ok = ok and not fails
        upd = max(1, c['repaints'])
        say('Verify    : %s%s  %d frames, %d segments; %d repaints (%s), %d stamps, %d un-stamps, %d map builds, '
            '%d map clears, %d row ends; %d figures as sprites (most sprites at once %d), %d sprite pixels compared, '
            '%d sprite switches in their row pass, %d window cells taken off the ULA with %d original figure pixels '
            'found on a sprite in the same colour and %d under a later figure\'s black edge; registers with R and '
            'all memory at every site -> %s' % (
                os.path.basename(r), poked, c['frames'], c['segments'], c['repaints'],
                ', '.join('%s %d' % (k[10:], v) for k, v in sorted(c.items()) if k.startswith('repaints: ')),
                c['stamps'], c['un-stamps'], c['map builds'], c['map clears'], c['row ends'],
                c['figures shown as sprites'], c['most sprites at once'], c['sprite pixels compared'],
                c['sprite switches'], c['window cells taken off the ULA'],
                c['original figure pixels found on a sprite, same colour'],
                c['original figure pixels under a later figure\'s black edge'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            stamps at a repaint: %s; not logged %d; un-stamps out of order %d; a ULA figure over a '
            'sprite figure %d' % (
                ', '.join('%s %d' % (k[21:], v) for k, v in sorted(c.items()) if k.startswith('stamps at a repaint: ')),
                c['stamps not logged (they stay on the ULA)'], c['un-stamps out of order (the log is dropped)'],
                c['a ULA figure over a sprite figure (the sprite shows in front)']))
        say('            hook time per update: %d T at the game\'s clock + %d T at 28 MHz on average, most %d T '
            '(3.5 MHz equivalent) in one update; %d pattern bytes uploaded; deepest stack use %d bytes' % (
                c['hook T at the game\'s clock'] // upd, c['hook T at 28 MHz'] // upd,
                c['most hook time in one update (T at 3.5 MHz)'], c['pattern bytes uploaded'],
                c['deepest stack use below a site\'s SP (bytes)']))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
        say('Unit      : forced calls and made-up stamps, not play: %s' % '; '.join(
            '%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ') and 'MHz' not in k))
        say('            every site at 3.5 / 7 / 14 / 28 MHz: %d ok, %d failed; negative controls: %d of %d caught' % (
            sum(v for k, v in u.items() if 'MHz ok' in k), sum(v for k, v in u.items() if 'MHz FAIL!' in k),
            len(controls['coverage']['caught']), len(negs)))
        for k in sorted(u):
            if k.startswith('  ') and k != '  examples':
                say('            %s' % k.strip()[:240])
    if not rzxs:
        say('Rebuild   : no recording supplied.')
    say('Result    : ' + (('PASSED' if rzxs else 'rebuild OK') if ok else 'FAILED'))
    return ok


def features(patch):
    """The build recipe's declarations (.nxcr), in the owner's order: sprites, menu and fonts, loading screen, other
    text, tiles and maps, music. `mapped` = a codec the catalogue checker decodes (export; preview only: nothing here
    has been through a Workbench edit round trip). `storage` = located, with its address, and NOT mapped: no codec
    fits it (figures and scenery are stored tile by tile; every string carries print control codes)."""
    def at(addr, n):                            # 48K: 4000 bank 5, 8000 bank 2, C000 bank 0
        return dict(bank={1: 5, 2: 2, 3: 0}[addr >> 14], offset=addr & 0x3FFF, length=n)

    def mono(label, kind, file, addr, width, height):
        return dict(label=label, kind=kind, access='preview', file=file, codec='nxcr.mono@1',
                    params=dict(width=width, height=height), spans=[at(addr, width // 8 * height)])
    figs = [dict(id=n, first_tile=t, cols=c, rows=r, frames=f, address=TILES + 8 * t, length=8 * c * r * f)
            for n, t, c, r, f in FIGS]
    figs += [dict(id='exit-hatch', first_tile=722, cols=4, rows=5, frames=1, address=0xAA90, length=160),
             dict(id='fred-outside', first_tile=742, cols=4, rows=5, frames=1, address=0xAB30, length=160),
             dict(id='tombstone', first_tile=906, cols=3, rows=3, frames=1, address=0xB050, length=72)]
    npat = patch.npat
    pat_spans = [dict(bank=12, offset=0, length=min(npat * 128, 16384))]
    if npat * 128 > 16384:
        pat_spans.append(dict(bank=13, offset=0, length=npat * 128 - 16384))
    return {
        'figure-tiles': dict(
            label='Figures: Fred, enemies, effects, pickups', binding='base', effect='display',
            description='Every figure of the game, 1 bit per pixel, 8 by 8 tiles one after another, each frame its '
                        'tiles row by row. Located, not mapped: no codec lays out tile-by-tile frames.',
            source='nexclash/fred.py: FIGS, TILES', categories=['sprites', 'animations'],
            storage=dict(format='spectrum-tiles-1bpp', tile_bytes=8, spans=[at(0x9900, 0xABD0 - 0x9900), at(0xB050, 72)],
                         figures=figs, inks='code operands, one per figure; nexclash/fred.py and games/fred.md'),
            verification='Compare each figure in play with the tiles at its address.'),
        'sprite-patterns': dict(
            label='Sprite patterns the build shows', binding='base', effect='display',
            description='%d 16 by 16 Next patterns, 4 bits per pixel (0 clear, 1 ink, 2 black body), made by the '
                        'build from the figure tiles; a figure uses up to four. Derived data, not a source to edit: '
                        'mapped for export, preview only in Workbench.' % npat,
            source='nexclash/fred.py: tables', categories=['sprites'],
            storage=dict(format='next-sprite-4bpp', count=npat, width=16, height=16, spans=pat_spans),
            verification='Compare the figures in play with the patterns.',
            mapped={'sprite-patterns': dict(
                label='Sprite patterns (index picture: 0 clear, 1 ink, 2 black body; dark greys by the codec)',
                kind='sprites', access='preview', file='sprite-patterns.png', codec='nxc.next-patterns-4bpp@1',
                params={}, spans=pat_spans)}),
        'menu': dict(
            label='Menu, FRED logo and control keys', binding='base', effect='display',
            description='The menu is one ROM-printed string of 390 bytes with AT, INK and PAPER codes; its logo is ROM '
                        'block graphics inside it. Key table and redefine prompt beside it. Located, not mapped: '
                        'the string carries control codes no text codec keeps.',
            source='games/fred.md Facts', categories=['menus', 'title'],
            storage=dict(format='rom-print-string', encoding='ASCII with control codes 0x10 INK, 0x11 PAPER, 0x16 AT, '
                         '0x17 TAB, 0x0D newline; 0x7F copyright; 0x80-0x8F block graphics', items=[
                             dict(id='menu-text', spans=[at(0xB098, 390)]),
                             dict(id='key-table', spans=[at(0x7D56, 10)], format='5 x (keyboard row, bit mask)'),
                             dict(id='redefine-prompt', spans=[at(0x7D97, 66), at(0x7DD9, 8)])]),
            verification='Read the menu on screen against the string.'),
        'fonts': dict(
            label='Fonts: the game\'s 21 user-defined characters', binding='base', effect='display',
            description='The small digits 0-9, the FRED name cells, the energy bar, gun and flag icons: 21 characters '
                        'of 8 by 8, copied to the UDG area at start. All other text uses the ROM font, which is not '
                        'in the game. Mapped for export; preview only in Workbench.',
            source='games/fred.md Facts', categories=['fonts', 'hud'],
            verification='Export the sheet and read the digits 0 to 9 from the fourth character down.',
            mapped={'udg-font': mono('User-defined characters A-U', 'fonts', 'udg-font.png', 0x8B62, 8, 168)}),
        'high-score-screen': dict(
            label='High-score screen pictures', binding='base', effect='display',
            description='The banner TODAY\'S GREATEST (256 by 20) and the four tombstones (256 by 65), plain rasters '
                        'drawn on the high-score screen the menu times out to. Mapped for export; preview only in '
                        'Workbench. Their attributes (4 values and 72 packed bytes) are located, not mapped.',
            source='games/fred.md Facts', categories=['title'],
            storage=dict(format='attribute-table', items=[dict(id='attract-attr-palette', spans=[at(0x82F6, 4)]),
                                                          dict(id='attract-attrs', spans=[at(0x82FA, 72)],
                                                               format='2 bits a cell, low bits first')]),
            verification='Let the menu time out and compare the two pictures with the exports.',
            mapped={'attract-banner': mono('Banner TODAY\'S GREATEST', 'title', 'attract-banner.png', 0x800C, 256, 20),
                    'attract-picture': mono('Four tombstones', 'title', 'attract-picture.png', 0x8342, 256, 65)}),
        'loading-screen': dict(
            label='Loading screen', binding='base', effect='display',
            description='The tape\'s loading picture: the first 6912 bytes of its CODE block (byte %d of the tape '
                        'file), still in screen memory when the game starts; the menu clears it. Mapped for export '
                        'from the player\'s tape; preview only in Workbench.' % LOADING[0],
            source='nexclash/fred.py: LOADING', categories=['loading-screens'],
            storage=dict(format='spectrum-screen', spans=[at(0x4000, 6912)],
                         tape='first 6912 bytes of the CODE block FRED 16384,30766'),
            verification='Load the tape and compare the picture.',
            mapped={'loading-screen': dict(
                label='Loading screen', kind='loading-screens', access='preview', file='loading-screen.png',
                codec='nxc.spectrum-loading-screen@1',
                params=dict(source='first-original', offset=LOADING[0], sha256={'target-0': LOADING[1]}), spans=[])}),
        'text': dict(
            label='Other text: panel, level end, game over, high scores, final and custom-game screens',
            binding='base', effect='language',
            description='ROM-printed strings of fixed length with AT, INK and PAPER codes inside, Spanish. Located, '
                        'not mapped: no text codec keeps the control codes.',
            source='games/fred.md Facts', categories=['text', 'hud'],
            storage=dict(format='rom-print-string', items=[
                dict(id='hud-labels', spans=[at(0x8C26, 128)]), dict(id='hud-bullets', spans=[at(0x65BD, 10)]),
                dict(id='hud-level', spans=[at(0x65C7, 10)]), dict(id='hud-height', spans=[at(0x65D1, 10)]),
                dict(id='hud-score-blank', spans=[at(0x6542, 12)]), dict(id='level-end', spans=[at(0xABD0, 100)]),
                dict(id='game-over', spans=[at(0x7C22, 16)]), dict(id='hiscore-entry', spans=[at(0x7ED9, 111)]),
                dict(id='hiscore-names', spans=[at(0x8000, 12)], format='4 x 3 characters'),
                dict(id='hiscore-values', spans=[at(0x8C0A, 24)], format='4 x 6 digit values'),
                dict(id='final-choice', spans=[at(0xB798, 141)]), dict(id='custom-game-prompt', spans=[at(0xB702, 54)]),
                dict(id='custom-game-lines', spans=[at(0xB599, 208)], format='8 x 26 bytes')]),
            verification='Read each message on screen against its string.'),
        'scenery': dict(
            label='Scenery blocks and the maze', binding='base', effect='display',
            description='Eight scenery blocks of 4 by 5 tiles (rope, walls, sky, sand) and the table that picks them. '
                        'The maze is not stored: the game makes it at each level start. Located, not mapped.',
            source='games/fred.md Facts', categories=['tiles', 'maps'],
            storage=dict(format='spectrum-tiles-1bpp', tile_bytes=8, items=[
                dict(id='scenery-blocks', spans=[at(0x9400, 1280)], format='8 blocks x 20 tiles, row by row'),
                dict(id='block-table', spans=[at(0x64D3, 14)], format='7 cell words: ink << 13 | first tile'),
                dict(id='maze', generated='by 0x61B4 at run time into 0xE000-0xE41F; not in the tape')]),
            verification='Compare the walls and ropes in play with the blocks.'),
        'sound': dict(
            label='Tunes and effects (ROM beeper)', binding='base', effect='audio',
            description='Two note tables played through the ROM beeper and the effect calls in code. Located from the '
                        'code; not compared with audio, not mapped.',
            source='games/fred.md Facts', categories=['music', 'sfx'],
            storage=dict(format='beeper-notes', items=[
                dict(id='attract-tune', spans=[at(0x828C, 106)], format='21 x (repeat + 1, pitch word, length word)'),
                dict(id='level-jingle', spans=[at(0xAFFF, 76)], format='19 x (length word, pitch word)'),
                dict(id='sfx', spans=[at(0x79EB, 0x7AB6 - 0x79EB)], format='code')]),
            verification='Listen to the high-score tune and the level-end jingle.'),
    }


def package_tape(a, z80, out, name, spr, rep, say, colours, toggles, checks, needs=()):
    """The .nxc for the player's tape: the tape gives the start state, the patch the build; infinite energy is a
    trainer, off unless chosen."""
    import hashlib
    from pathlib import Path
    from . import nxc, nxcout
    src = Path(z80)
    tapes = getattr(a, 'tape', None) or []
    if len(tapes) > 1 or colours or toggles:
        raise ValueError('Fred: one tape, no colour sets, no toggles')
    tape = Path(tapes[0]) if tapes else src.parent / TAPE
    if not tape.is_file() or hashlib.sha256(tape.read_bytes()).hexdigest() != TAPE_SHA256:
        raise ValueError('Expected %s with SHA-256 %s' % (TAPE, TAPE_SHA256))
    if hashlib.sha256(tape.read_bytes()[LOADING[0]:LOADING[0] + 6912]).hexdigest() != LOADING[1]:
        raise ValueError('the loading picture is not at byte %d of the tape' % LOADING[0])
    nxc.ZX0_DIR = nxcout.zx0_dir()
    proof = nxcout.proof(rep, nxcout.md5(src), nxcout.md5(spr), getattr(a, 'quick', None), checks)
    proof['hardware'] = 'Untested on a physical Next.'
    info = dict(version='1.0', publisher=PUBLISHER, build='Fred 1.0',    # no fix_label: the standard "Colour clash fix"
                trainers_played='Infinite energy: the replayed recording was made with it; the trainer itself '
                                'was not played in this build. It starts off.')
    who = nxcout.patch_by(a)[0]
    if who:
        info['patch_by'] = who
    packed, *_ = nxc.make(str(tape), str(spr), dict(file=TAPE, title='Fred'), info, start=str(src), proof=proof)
    packed = nxc.import_pok(packed, str(tape), POK, only=['Infinite energy'])
    game, default = tape.read_bytes(), Path(spr).read_bytes()
    if nxc.apply(packed, game=game, chosen=()) != default:
        raise ValueError('the .nxc applied to the tape does not give the sprite .nex')
    off, on = nxc.nex_banks(default), nxc.nex_banks(nxc.apply(packed, game=game, chosen=('Infinite energy',)))
    bank = bytearray(off[5])
    if bank[ENERGY[0] - 0x4000] != ENERGY[1]:
        raise ValueError('the build\'s energy byte is not the tape\'s')
    bank[ENERGY[0] - 0x4000] = ENERGY[2]
    if {**off, 5: bytes(bank)} != on:
        raise ValueError('the trainer changes more than its one byte')
    a.nxcr_media = [tape]
    dst = Path(out) / (name + '.nxc')
    dst.write_bytes(packed)
    say('NXC       : %s for the tape %s: applied to it, the sprite .nex byte for byte; trainer "Infinite energy" '
        '(POKE %d,%d) off by default, on = that one byte' % (dst.name, TAPE, ENERGY[0], ENERGY[2]))
    return str(dst)
