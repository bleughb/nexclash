"""International Match Day (Ocean, 1986, 128K) engine 'international_match_day': every player, the keeper, the ball and
its shadow as hardware sprites; pitch, lines, goals, crowd, clock, score and menus stay on the ULA. Facts and design:
games/international_match_day.md; hooks: asm/international_match_day_hooks.asm; sites:
docs/sites/international_match_day.json.

The game draws each figure by XOR straight to the screen, old and new image in one pass, and repaints the colour cells
under it. The build makes those stores NOPs and hooks the draw (e_pl: the new image as 2 x 2 4-bit patterns), the
ball draw (e_ball), the match loop after its draws (e_commit: sprites in depth order) and the match loop's exit
(e_exit: all hidden). Hooks live in alt ROM image 1 and map their own RAM page at MMU3 with interrupts on (the IM 2
handler never touches 0x6000-0x7FFF). The engine brings its own verify and boot check (the generic ones are 48K only).
"""
import collections
import hashlib
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, simrun, visiblecheck

ENGINE = 'international_match_day'
T = sitetable.load(ENGINE)
S = T.site
CMP = list(hooklib.CMP_R)               # R included: the game reads R (local.r.read)

DRAW, BALL = S('local.draw.call'), S('local.ball.call')
COMMIT, EXIT = S('local.match.commit'), S('local.match.exit')
SCENE = S('local.scene.start')
XOR_LO, XOR_HI = S('local.xor.loops'), S('local.xor.end')
CELL_LO, CELL_HI = S('local.cell.paint'), S('local.cell.end')
BALL_LO, BALL_HI = S('local.ball.loop'), S('local.ball.end')
RECS, ROWS = S('figure.table'), S('local.draw.rows')
B_SCR, S_SCR = S('local.ball.screen'), S('local.shadow.screen')
B_GFX, S_GFX = S('local.ball.gfx'), S('local.shadow.gfx')
TAIL = S('start.tail')
TAIL_N = 60                             # not-address: the tail's free bytes (write-first in the recording and a free run)
NOPS_WANT = {'xor': (0x12, 32), 'cell': (0x77, 6), 'ball': (0x12, 4)}   # not-address: opcode and store count per range
ROM_ORG = 0x2300                        # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their 16K bank
STPAGE, ST_BANK, GAMEPAGE = 26, 13, 11  # not-address: hook RAM page (asm STPAGE), its bank, MMU3's game page
ST = 0x6000                             # not-address: MMU3's window (asm ST)
ST_N = 0x2000                           # not-address: the page's size
FIG, ENT, NENT, NFIG = 0x20, 8, 19, 17  # not-address: entry table offset in the page, entry size, entries, figures
BALL_E, SHAD_E = 17, 18                 # not-address: ball and shadow entries
E_SHOWN, V_BAD = 7, 22                  # not-address: entry field, hook RAM offset (asm)
TSMR = 0x200                            # not-address: span tables in the page (asm TSMR, TSML = TSMR + 256)
TSML = TSMR + 256
NIBT = 0x800                            # not-address: nibble tables in the page (asm NIBT): ink i at + 0x200 i
CPTR, CACHE_A, CACHE_B = 0x100, 0x430, 0x1C00   # not-address: image cache pointers and areas in the page (asm CPTR)
SOLB, SOLS = 0x1800, 0x1A00           # not-address: solid nibble tables (asm SOLB, SOLS): the ball, the shadow
PTGT = 0x140                            # not-address: pace targets in the page (asm PTGT)
T_LINE = 228                            # not-address: T a video line, 128K timing
# The original's time of the XOR draw (local.xor.dispatch to its return) and of the ball draw, T at 3.5 MHz: the mean over
# the recording's first 9000 frames (19,861 draws, 3,450 ball draws, interrupts inside them included), by dispatch
# (local.draw.key) and the clear bit (local.draw.rows bit 7); dispatches the recording never used take dispatch 6's.
DRAW_T = {(1, 0): 2844, (1, 1): 3133, (2, 0): 5143, (2, 1): 5786, (3, 0): 6595, (3, 1): 7144, (4, 0): 5741,
          (4, 1): 6682, (5, 0): 7349, (5, 1): 9068, (6, 0): 6900, (6, 1): 7969}
BALL_T = (1968, 2056)                   # shadow not shown, shown
FILLN, SOCKROW, BALLINK, SHADINK = 9, 24, 8, 1   # not-address: pixel values and the socks rows (asm)
NSETS = 31                              # not-address: figure pattern sets (asm)
REC = 27                                # not-address: bytes a figure record
BANK_N = hwaddr.BANK_SIZE
MAX_CLEARANCE = 64                      # not-address: stack bytes below SP a hook may leave different
SCREEN_END = hwaddr.ATTR + hwaddr.ATTR_SIZE
KINDS = {DRAW: 'p', BALL: 'b', COMMIT: 'c', EXIT: 'x', SCENE: 's'}
INTERIORS = {a + k: a for a in KINDS for k in (1, 2)}
PCS = set(KINDS) | set(INTERIORS)


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 64K view the sites table reads (the converter's snapshot carries no machine field)."""
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(hwaddr.SCREEN) + bytes(flat)


def _paged(snap):
    return snap.port7ffd & 7 if snap.is128 else 0


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[_paged(snap)])


def is_international_match_day(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        snap = _View(flat_of(snap))
    return T.accepts(snap)


def nop_sites(peek):
    """The screen and cell stores, found by instruction (never typed in): {address: original opcode}."""
    out = {}
    for key, lo, hi in (('xor', XOR_LO, XOR_HI), ('cell', CELL_LO, CELL_HI), ('ball', BALL_LO, BALL_HI)):
        op, want = NOPS_WANT[key]
        mem = [0] * hwaddr.SCREEN + [peek(a) for a in range(hwaddr.SCREEN, 0x10000)]   # not-address: 64K
        a, got = lo, []
        while a < hi:
            text, n = simrun.disasm(mem, a)
            if n == 1 and mem[a] == op:
                got.append(a)
            a += n
        if len(got) != want:
            raise ValueError('%s stores: %d found, %d expected' % (key, len(got), want))
        out.update({x: op for x in got})
    return out


def nib_tables():
    """{ink: (pixels 0-1 page, pixels 2-3 page)}: index = 4 image bits (high nibble) and their 4 span bits (low);
    a pixel is 1 + ink where the image bit is set, FILLN inside the span, else 0 (asm NIB4)."""
    out = {}
    for ink in range(8):
        a, b = bytearray(256), bytearray(256)
        for idx in range(256):
            bb, ss = idx >> 4, idx & 15
            nib = [1 + ink if bb >> (3 - j) & 1 else FILLN if ss >> (3 - j) & 1 else 0 for j in range(4)]
            a[idx], b[idx] = nib[0] << 4 | nib[1], nib[2] << 4 | nib[3]
        out[ink] = (bytes(a), bytes(b))
    return out


def targets():
    """The pace targets as the hooks read them (PTGT): draw (dispatch 0-8) x clear bit, then the ball; 1/16 lines."""
    from .hooklib import lines16
    out = []
    for d in range(9):
        for c in (0, 1):
            out.append(lines16(DRAW_T.get((d, c), DRAW_T[(6, c)]), T_LINE))
    out += [lines16(t, T_LINE) for t in BALL_T]
    return out


def state_page():
    """The hook RAM page as the build loads it: entries hidden, image caches empty, span, nibble and solid tables, pace targets."""
    p = bytearray(ST_N)
    for k in range(NENT):
        p[FIG + k * ENT + E_SHOWN] = 0xFF
    for x in range(256):
        r = l = x
        for s in (1, 2, 4):
            r |= r >> s
            l = (l | l << s) & 0xFF
        p[TSMR + x], p[TSML + x] = r, l
    for ink, (a, b) in nib_tables().items():
        p[NIBT + 0x200 * ink:NIBT + 0x200 * ink + 256] = a
        p[NIBT + 0x200 * ink + 256:NIBT + 0x200 * ink + 512] = b
    for k in range(NFIG):                 # each figure's image cache (asm CPTR), marked empty
        a = CACHE_A + 88 * k if k < 11 else CACHE_B + 88 * (k - 11)
        p[CPTR + 2 * k:CPTR + 2 * k + 2] = (ST + a).to_bytes(2, 'little')
        p[a] = 0xFF
    for i, v in enumerate(targets()):
        p[PTGT + 2 * i:PTGT + 2 * i + 2] = v.to_bytes(2, 'little')
    for page, ink in ((SOLB, BALLINK), (SOLS, SHADINK)):
        for idx in range(256):
            nib = [ink if (idx >> 4 | idx) >> (3 - j) & 1 else 0 for j in range(4)]
            p[page + idx], p[page + 256 + idx] = nib[0] << 4 | nib[1], nib[2] << 4 | nib[3]
    return bytes(p)


class Patch:
    name = 'International Match Day: players, keeper, ball and shadow -> hardware sprites (alt ROM hooks, MMU3 hook RAM, XOR stores NOPed)'

    def __init__(self, hooks=True, rom_code=None, keep_stores=False):
        self.hooks = hooks
        self.prof = load_profile() if hooks else None
        self.rom_code = (rom_code or bytes.fromhex(self.prof['hooks']['rom'])) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in self.prof['hooks']['syms'].items()} if hooks else {}
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) if hooks else b''
        self.setup_call = self.syms['setup'] if hooks else None
        self.hook_page_data = b''
        self.uses_printer_buffer = True         # the game reads 0x5B00 (A0): the tail goes elsewhere
        self.keep_printer_buffer = True
        self.keep_stores = keep_stores
        self.tail_addr = TAIL
        self.max_tail = TAIL_N
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 120 > 0x3D00:        # not-address: DivMMC traps from 0x3D00
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (0x2000, 0x4000)          # not-address: size, mask or offset
        from skoolkit import ROM128
        rom = open(ROM128[1], 'rb').read()
        page = bytearray(rom[0x2000:0x4000])    # not-address: size, mask or offset
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.altrom_low = (ALT_PAGE + 1, rom[:8192])
        self.sites = []
        self.extra_banks = {}

    def hook_sites(self, ram):
        s = self.syms
        c = lambda t: b'\xCD' + t.to_bytes(2, 'little')
        peek = lambda a: ram[a - hwaddr.SCREEN]
        want = [(DRAW, c(s['e_pl'])), (BALL, c(s['e_ball'])), (COMMIT, c(s['e_commit'])), (EXIT, c(s['e_exit'])),
            (SCENE, c(s['e_scene']))]
        if not self.keep_stores:
            want += [(a, b'\x00') for a in sorted(nop_sites(peek))]
        return [(a, bytes(ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(n)]), n) for a, n in want]

    def apply(self, snap):
        ram = bytearray(flat_of(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the International Match Day dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        if self.hooks:
            self.sites = self.hook_sites(ram)
            for a, old, new in self.sites:
                ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
            snap.banks[5] = bytes(ram[:BANK_N])
            snap.banks[2] = bytes(ram[BANK_N:2 * BANK_N])
            self.extra_banks[ST_BANK] = state_page() + bytes(ST_N)
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]


class PlainPatch(Patch):
    name = 'International Match Day plain conversion (alt ROM = Sinclair ROM 1)'

    def __init__(self):
        Patch.__init__(self, hooks=False)


# ---- the Next side and one hook event ------------------------------------------------------------------------------------

def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def alt_of(patch):
    alt = bytearray(hwaddr.SCREEN)
    alt[:0x2000] = patch.altrom_low[1]          # not-address: size, mask or offset
    alt[0x2000:hwaddr.SCREEN] = patch.page      # not-address: size, mask or offset
    return alt


class Ns:
    """The Next side that lasts from event to event: sprites, patterns, NextRegs, the hook RAM page."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(16384)         # not-address: size, mask or offset
        self.nr = {7: 0, 0x15: 0}
        self.page = bytearray(state_page())
        self.pace = collections.Counter()

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs = [list(a) for a in self.attrs]
        q.pattern, q.nr, q.page = bytearray(self.pattern), dict(self.nr), bytearray(self.page)
        q.pace = collections.Counter()
        return q


class _Next(hooklib.NextModel):
    """NextModel plus MMU3: the hook RAM page swapped into the simulator's 0x6000-0x7FFF while mapped."""

    def __init__(self, sim, ns, **kw):
        hooklib.NextModel.__init__(self, sim, **kw)
        self.ns, self.mapped, self.under, self.bad = ns, False, None, []

    def nextreg(self, reg, v):
        if reg == 0x53:                         # not-address: NextReg MMU3
            m = self.sim.memory
            if v == STPAGE and not self.mapped:
                self.under = bytes(m[ST:ST + ST_N])
                m[ST:ST + ST_N] = self.ns.page
                self.mapped = True
            elif v == GAMEPAGE and self.mapped:
                self.ns.page[:] = m[ST:ST + ST_N]
                m[ST:ST + ST_N] = self.under
                self.mapped = False
            else:
                self.bad.append((v, self.mapped))
        hooklib.NextModel.nextreg(self, reg, v)


def flat64(M):
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


def patched_mem(patch, mem, alt):
    p = bytearray(mem)
    p[0:hwaddr.SCREEN] = alt
    for a, old, new in patch.sites:
        p[a:a + len(new)] = new
    return p


def _run(sim, stop, limit=3000000):   # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


SITE_BYTES = set()


def hook_event(patch, kind, pc, mem, R, ns, alt, Sim, speed=0):
    """Run the original and the patched game from one state to the site's return (pc + 3, same SP).
    -> (failures, original memory after, patched memory after)."""
    from .simpool import machine
    f = []
    sp0, back = R[12], pc + 3

    def stop(r):
        return r[24] == back and r[12] == sp0
    o = bytearray(mem)
    o[0:hwaddr.SCREEN] = alt
    so = machine(Sim, o, list(R), 'o', copy=True)
    if not _run(so, stop):
        return ['original did not return'], None, None
    oa = bytes(so.memory)
    t_orig = so.registers[25] - R[25]
    sp = machine(Sim, patched_mem(patch, mem, alt), list(R), 'p', copy=True)
    ns.nr[7] = speed
    nm = _Next(sp, ns, speed=speed, t_line=228, lines=311)
    nm.attrs, nm.pattern, nm.nr = ns.attrs, ns.pattern, ns.nr
    low = [sp0]
    t0 = nm.now()
    try:
        n, ops, m, Rr = 0, sp.opcodes, sp.memory, sp.registers
        while not stop(Rr):
            ops[m[Rr[24]]]()
            if Rr[12] < low[0] and sp0 - Rr[12] < 0x8000:      # not-address: size, mask or offset
                low[0] = Rr[12]
            n += 1
            if n > 3000000:                                    # not-address: instruction budget
                return ['patched did not return'], None, None
    except Exception as e:                                     # a model failure is a failure of the case
        return ['patched code raised %s' % str(e)[:80]], None, None
    ns.pace[kind] += nm.now() - t0
    ns.pace[kind + '#'] += 1
    ns.pace[kind + 'o'] += t_orig
    pa = bytes(sp.memory)
    ro, rp = so.registers, sp.registers
    diff = [k for k in CMP if ro[k] != rp[k]]
    if diff:
        f.append(('registers differ', diff, [ro[k] for k in diff], [rp[k] for k in diff]))
    if sp0 - low[0] > MAX_CLEARANCE:
        f.append(('hook stack too deep', sp0 - low[0]))
    if ns.nr[7] != speed:
        f.append(('speed not restored', ns.nr[7], speed))
    if nm.mapped or nm.bad:
        f.append(('hook RAM page left mapped or mapped twice', nm.mapped, nm.bad[:2]))
    md, kept = [], 0
    for a in range(hwaddr.SCREEN, 0x10000):                    # not-address: 64K
        if oa[a] == pa[a]:
            continue
        if 0 < (sp0 - a) & 0xFFFF <= MAX_CLEARANCE or a in SITE_BYTES:
            continue
        if kind in 'pb' and hwaddr.SCREEN <= a < SCREEN_END and pa[a] == mem[a]:
            kept += 1                                          # a figure byte or cell the original drew: left alone
            continue
        md.append(a)
    if md:
        f.append(('memory differs', len(md), ['%04X' % a for a in md[:4]]))
    wrote = [a for a in range(hwaddr.SCREEN, SCREEN_END) if pa[a] != mem[a]]
    if wrote:
        f.append(('patched hook wrote the screen', len(wrote), '%04X' % wrote[0]))
    if kind in 'sx' and ns.nr.get(0x15, 0) & 1:
        f.append('sprites left on over a full-screen scene')
    if ns.page[V_BAD]:
        f.append(('no free pattern set', ns.page[V_BAD]))
    ns.kept = kept
    ns.cells = sum(1 for a in range(hwaddr.ATTR, SCREEN_END) if oa[a] != mem[a])
    return f, oa, pa


# ---- what the sprites must show (the design, from the game's own memory at the event) ------------------------------------

def _y_of(a):
    """Screen address -> pixel row."""
    return ((a >> 8) & 7) | ((a >> 2) & 0x38) | (((a >> 8) << 3) & 0xC0)


def _span(bits):
    """bits: list of 0/1 left to right -> 1 from the first to the last set bit."""
    on = [i for i, b in enumerate(bits) if b]
    return [1 if on and on[0] <= i <= on[-1] else 0 for i in range(len(bits))]


def figure_image(mem, ix, hl):
    """The new image the draw at local.draw.call shows for record IX: (key, {(x, y): pixel}) or None (no column on screen).
    The image's last byte: the record's buffer +20 (bit 5 of +0 clear) or +22 (set); on the bottom-edge path (bit 6 set)
    the copy the game rebuilt and hands the draw in HL (proved on the whole recording's draws)."""
    rec = mem[ix:ix + REC]
    cols = rec[2]
    if not cols:
        return None
    a = rec[8] | rec[9] << 8
    yb, col = _y_of(a), a & 31
    left = col - 2 if cols < 3 and col < 16 else col - (cols - 1)
    rows = min(mem[ROWS] & 127, 32)
    p = hl if rec[0] & 0x40 else (rec[22] | rec[23] << 8) if rec[0] & 0x20 else (rec[20] | rec[21] << 8)
    inks, inkk = 1 + (rec[14] & 7), 1 + (rec[15] & 7)
    out = {}
    for r in range(rows):
        cr = 31 - r
        bits = []
        for j in (2, 1, 0):
            b = mem[(p - 3 * r - j) & 0xFFFF]
            bits += [(b >> (7 - i)) & 1 for i in range(8)]
        sp = _span(bits)
        ink = inkk if cr >= SOCKROW else inks
        for i in range(24):
            v = ink if bits[i] else FILLN if sp[i] else 0
            if v:
                out[(left * 8 + i, yb - r)] = v
    return yb, out


def small_image(mem, scr, gfx, rows, ink):
    a = mem[scr] | mem[scr + 1] << 8
    if not hwaddr.SCREEN <= a < hwaddr.ATTR:
        return None
    p = mem[gfx] | mem[gfx + 1] << 8
    yb, left = _y_of(a), (a & 31) - 1
    out = {}
    for r in range(rows):
        bits = []
        for j in (1, 0):
            b = mem[(p - 2 * r - j) & 0xFFFF]
            bits += [(b >> (7 - i)) & 1 for i in range(8)]
        sp = _span(bits)
        for i in range(16):
            if bits[i] or sp[i]:
                out[(left * 8 + i, yb - r)] = ink
    return yb, out


def composite(model):
    """model: {entry: (key, pixels)} -> {(x, y): pixel} on the screen, in the build's depth order."""
    order = []
    if SHAD_E in model:
        order.append(SHAD_E)
    keys = {k: v[0] for k, v in model.items()}
    if SHAD_E in model and BALL_E in model:
        keys[BALL_E] = keys[SHAD_E]
    order += sorted((k for k in model if k != SHAD_E), key=lambda k: (keys[k], k))
    out = {}
    for k in order:
        for (x, y), v in model[k][1].items():
            if 0 <= x < 256 and 0 <= y < 192:             # not-address: the screen in pixels
                out[(x, y)] = v
    return out


def sprite_pixels(ns):
    """{(x, y): pixel} of the shown sprites on the screen (sprite 127 in front)."""
    out = {}
    if not ns.nr.get(0x15, 0) & 1:
        return out
    for a in ns.attrs:
        if not a[3] & 0x80:
            continue
        X, Y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        base = (a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0)
        for j in range(16):
            for i in range(16):
                b = ns.pattern[(base + j * 8 + i // 2) & 0x3FFF]
                v = (b >> 4 if not i & 1 else b) & 15
                px, py = ((X + i) & 511) - 32, ((Y + j) & 511) - 32
                if v and 0 <= px < 256 and 0 <= py < 192:   # not-address: the screen in pixels
                    out[(px, py)] = v
    return out


def model_event(model, kind, mem, R):
    """The design's model of the shown figures, updated at an event (before the code runs: the draw's inputs)."""
    if kind == 'p':
        ix = R[8] << 8 | R[9]
        d = ix - RECS
        if 0 <= d < NFIG * REC and not d % REC:
            img = figure_image(mem, ix, R[6] << 8 | R[7])
            if img is None:
                model.pop(d // REC, None)
            else:
                model[d // REC] = img
    elif kind == 'x':
        model.clear()


def model_ball(model, mem):
    for k, scr, gfx, rows, ink in ((BALL_E, B_SCR, B_GFX, 5, BALLINK), (SHAD_E, S_SCR, S_GFX, 1, SHADINK)):
        img = small_image(mem, scr, gfx, rows, ink)
        if img is None:
            model.pop(k, None)
        else:
            model[k] = img


# ---- verify ---------------------------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original (C simulator); at every hook site run original and patched from the same state and compare
    registers (R included) and memory; at each commit compare the shown sprites' pixels with the design's model of the
    figures drawn. -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = alt_of(patch)
    Sim = _rw()
    ns = Ns(patch)
    SITE_BYTES.clear()
    for a, old, new in patch.sites:
        SITE_BYTES.update(range(a, a + len(new)))
    states, model, hits = [], {}, collections.Counter()
    st = {'frame': 0}
    fr = collections.Counter()
    pace = collections.defaultdict(list)

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_pc(pc, sim):
        hits[pc] += 1
        if pc in INTERIORS:
            return
        kind = KINDS[pc]
        R = list(sim.registers)
        mem = flat64(sim.memory)
        if collect and c['collected ' + kind] < collect:
            c['collected ' + kind] += 1
            states.append((kind, pc, R, bytes(mem), ns.copy(), dict(model)))
        model_event(model, kind, mem, R)
        c['events ' + kind] += 1
        t_b = ns.pace[kind] - ns.pace[kind + 'o']
        fl, oa, pa = hook_event(patch, kind, pc, mem, R, ns, alt, Sim)
        fr['T'] += ns.pace[kind] - ns.pace[kind + 'o'] - t_b
        fr[kind] += 1
        if oa is not None:
            if kind == 'b':
                model_ball(model, oa)
            if kind in 'pb' and not fl:
                c['screen bytes kept out'] += ns.kept
                c['visible colour cells the original draw wrote'] += ns.cells
            c['visible colour cells a converted hook wrote (figure colour)'] += sum(
                1 for a in range(hwaddr.ATTR, SCREEN_END) if pa[a] != mem[a])
        if kind == 'c' and not fl:
            want, got = composite(model), sprite_pixels(ns)
            c['sprite pixels compared'] += len(set(want) | set(got))
            c['most figures'] = max(c['most figures'], len(model))
            c['visible colour cells checked'] += len({(x >> 3, y >> 3) for x, y in want})
            if set(want) != set(got):
                fl.append(('sprite pixels differ from the figures', len(set(want) - set(got)), len(set(got) - set(want))))
            else:
                bad = sum(1 for k in want if want[k] != got[k])
                c['pixel colours checked'] += len(want)
                if bad:
                    fl.append(('sprite pixel colours differ from the figures', bad))
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    def frame_end(sim):
        st['frame'] += 1
        for k in ('T', 'p', 'c'):
            pace[k].append(fr[k])
        fr.clear()
    fc, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    for a, b in INTERIORS.items():
        if hits[a] > hits[b] + 1:
            c['jump into a patched instruction (%X)!' % a] += 1
    c['frames'] = fc
    c['hooks never run'] = sum(1 for a in KINDS if not hits[a])
    for k in 'pbcxs':
        if ns.pace[k + '#']:
            c['hook T/call %s' % k] = int(ns.pace[k] / ns.pace[k + '#'])
            c['extra T/call %s' % k] = int((ns.pace[k] - ns.pace[k + 'o']) / ns.pace[k + '#'])
    if pace['T']:
        c['extra T a frame mean'] = int(sum(pace['T']) / len(pace['T']))
        c['extra T a frame worst'] = max(pace['T'])
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

def unit_tests(patch, states, neg=None):
    """Every collected state again at the four speeds (speed given back, registers, memory, pixels at commits)."""
    c = collections.Counter()
    alt = alt_of(patch)
    Sim = _rw()
    SITE_BYTES.clear()
    for a, old, new in patch.sites:
        SITE_BYTES.update(range(a, a + len(new)))
    for kind, pc, R, mem, ns0, model0 in states:
        for speed in hooklib.CLOCKS:
            ns = ns0.copy()
            model = dict(model0)
            model_event(model, kind, mem, R)
            fl, oa, pa = hook_event(patch, kind, pc, bytearray(mem), R, ns, alt, Sim, speed=speed)
            c['cases'] += 1
            if kind == 'c' and not fl and composite(model) != sprite_pixels(ns):
                fl.append('sprite pixels differ from the figures')
            for k in fl:
                c['%s at speed %d: %s!' % (kind, speed, k[0] if isinstance(k, tuple) else k)] += 1
    return c


def _rom_with(patch, old, new, every=False):
    code = bytearray(patch.rom_code)
    if every:
        return bytes(code.replace(old, new))
    if code.count(old) != 1:
        raise ValueError('negative control: %s found %d times in the hooks' % (old.hex(), code.count(old)))
    i = code.find(old)
    code[i:i + len(old)] = new
    return bytes(code)


NEG_FRAMES = 4000                       # not-address: frames a negative control replays (the match starts near 3170)
NEGATIVES = ('sprites never shown', 'figures left on the screen', 'R not handed back', 'socks colour ignored')


def negative_patches(patch):
    out = []
    for n in NEGATIVES:
        if n == 'sprites never shown':
            p = Patch(rom_code=_rom_with(patch, b'\xF6\xC0', b'\xF6\x40'))         # spr: OR 0xC0 -> OR 0x40
        elif n == 'figures left on the screen':
            p = Patch(keep_stores=True)
        elif n == 'socks colour ignored':
            p = Patch(rom_code=_rom_with(patch, b'\xFE\x18\x3A', b'\xFE\x40\x3A'))  # drow: CP SOCKROW -> CP 64
        else:
            p = Patch(rom_code=_rom_with(patch, b'\xED\x4F', b'\x00\x00', every=True))  # every LD R,A: R left as the hooks leave it
        out.append((n, p))
    return out


def _applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(z80))
    return p


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and tail, with and without NEXLOAD: every register and every RAM byte 0x4000-0xFFFF is the
    snapshot's own (patched sites included) except the start-up tail's bytes (A0: unused over the recording)."""
    import copy
    from . import z80tonex as zt, nextboot
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        p = copy.deepcopy(patch)
        p.apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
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
        ram = flat_of(s)
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN] and not TAIL <= a < TAIL + TAIL_N]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


VIS_METHOD = ('attribute bytes each draw, ball, commit and exit event writes, original and hook build, at every event of the '
              'replay; cells checked = the screen cells each shown figure\'s pixels fall in at every commit')


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (players, keeper, ball and shadow -> sprites; pitch, lines, crowd, HUD and menus stay on the ULA)' % ENGINE)
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = PlainPatch()
    zt.convert(z80, plain, TAIL, True, quiet=True, patch=pp)
    bad = boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, TAIL, True, quiet=True, patch=patch)
    bad2 = boot_check(spr, z80, patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    ok = not bad and not bad2
    outcomes = {}
    quick = getattr(a, 'quick', None)
    negs = list(negative_patches(patch))     # built first: a control whose bytes are not found fails in seconds
    for r in list(a.rzx or []):
        cc, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        reached = cc['events c'] > 0                           # a quick run may end before the first match (about frame 3169)
        ok = ok and not fails and (reached or bool(quick))
        say('Verify    : %s  %d frames; draws %d, balls %d, commits %d, exits %d; %d screen bytes kept out; %d sprite pixels '
            'compared; most figures %d -> %s' % (os.path.basename(r), cc['frames'], cc['events p'], cc['events b'],
                                                 cc['events c'], cc['events x'], cc['screen bytes kept out'],
                                                 cc['sprite pixels compared'], cc['most figures'],
                                                 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            hook T per call: %s; extra over the original: %s; extra T a frame: mean %d, worst %d (of %d T a 128K frame)' % (
            {k[-1]: v for k, v in cc.items() if k.startswith('hook T/call')},
            {k[-1]: v for k, v in cc.items() if k.startswith('extra T/call')},
            cc['extra T a frame mean'], cc['extra T a frame worst'], 70908))
        vis = (cc['visible colour cells checked'], cc['visible colour cells a converted hook wrote (figure colour)'],
               cc['visible colour cells the original draw wrote'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, vis[0], vis[1], vis[2])
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d' % (VIS_METHOD, vis[0], vis[1], vis[2]))
        u = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf and (u['cases'] > 0 or not reached)
        say('Unit      : %d cases (collected states x 4 speeds) -> %s' % (u['cases'], 'PASS' if not uf else 'FAIL %s' % uf))
        for n, p in negs:
            _applied(p, z80)
            nc, _ = verify(p, r, stop=min(quick or NEG_FRAMES, NEG_FRAMES))
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            got = bool(k) if nc['events p'] or nc['events c'] else None
            outcomes[n] = True if outcomes.get(n) or got else got if outcomes.get(n) is None else outcomes[n]
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED' if outcomes[n] is not None else 'never reached'))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(v for v in outcomes.values() if v is not None or not quick)   # quick: never reached = not measured
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
