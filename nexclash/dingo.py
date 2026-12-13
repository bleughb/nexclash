"""Dingo (48K) - engine 'dingo': every moving figure as a hardware sprite over the game's own XOR plots (overlay).
Facts and decisions: games/dingo.md; hooks: asm/dingo_hooks.asm; sites: docs/sites/dingo.json.

Six figures: four monster records, Dingo and Ted. Five plotters XOR the old and the new 16 x 16 image of a figure into the
ULA; nothing reads the pixels back. The plotter entries record the figure's place and picture in a shadow table, one
CALL at the end of each update commits it to the sprites (a figure not plotted in the update is hidden), the walk-in
between levels commits at once and the game loop's exit hides everything. The 36 attribute stores of the figures' colour
paint are CP (HL) (same 7 T): the scenery cells keep their colours, the colour is the sprite's.
"""
import collections
import copy
import hashlib
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable
from .detectors import is_dingo      # noqa: F401  (the registry's detector)

T = sitetable.load('dingo')
S = T.site
PLOT_M, PLOT_P, PLOT_T, WALK = S('plotter.entry'), S('local.plotter.player'), S('local.plotter.ted'), S('local.plotter.walkin')
COMMIT, LEAVE, LEAVE_TO, LOOPFLAG = S('local.commit.point'), S('local.loop.exit'), S('local.leave.target'), S('local.var.loop_flag')
PAINT = (S('local.attr.paint.monster'), S('local.attr.paint.player'), S('local.attr.paint.ted'))
STORE_OFFS = (0, 2, 7, 9, 32, 34, 38, 40, 42, 47, 49, 51)     # not-address: the LD (HL),A offsets in each paint window
TABLE, RECSZ, NREC = S('figure.table'), S('figure.size'), S('figure.count')
GFX_M, GFX_T, GFX_D = S('local.gfx.monster'), S('local.gfx.ted'), S('local.gfx.dingo')
VD, VT = S('local.var.dingo'), S('local.var.ted')
SCRATCH = S('scratch.area')
SCRATCH_SIZE = 0x400                    # not-address: the hooks' bytes in scratch.area (code and variables)
ROM = hwaddr.BANK_SIZE
NSPR = 6                                # not-address: sprites used
ESIZE = 8                               # not-address: bytes of a shadow entry
CMP = hooklib.CMP_R                     # every register, R included: the hooks keep R
DEAD = 96                               # stack bytes below SP a hook may leave different
# the plotters' own code ranges (their writes are the figure's pixels): (start, end, figure; 'M' = the record in IX)
RANGES = ((PLOT_M, PLOT_M + 0xB9, 'M'), (PLOT_P, PLOT_P + 0x95, 4), (PLOT_T, PLOT_T + 0xD2, 5),
          (WALK, WALK + 0xEE, 4))                # not-address: the routines' lengths
# kind: (resume pc, name)
SITE_KINDS = {PLOT_M: (PLOT_M + 3, 'monster', 'e_mon'), PLOT_P: (PLOT_P + 4, 'dingo', 'e_dingo'),
              PLOT_T: (PLOT_T + 4, 'ted', 'e_ted'), WALK: (WALK + 3, 'walk-in', 'e_walk'),
              COMMIT: (COMMIT + 3, 'commit', 'e_commit'), LEAVE: (LEAVE_TO, 'exit', 'e_exit')}
INTERIORS = {PLOT_P + 1: PLOT_P, PLOT_P + 2: PLOT_P, PLOT_P + 3: PLOT_P, PLOT_T + 1: PLOT_T, PLOT_T + 2: PLOT_T,
             PLOT_T + 3: PLOT_T, PLOT_M + 1: PLOT_M, PLOT_M + 2: PLOT_M, WALK + 1: WALK, WALK + 2: WALK,
             COMMIT + 1: COMMIT, COMMIT + 2: COMMIT, LEAVE + 1: LEAVE, LEAVE + 2: LEAVE}
STORES = [b + o for b in PAINT for o in STORE_OFFS]
HEAD, WALKHALT = S('local.loop.head'), S('local.walk.halt')
PAINT_ENTRY = {S('local.paint.monster'): 'monster', S('local.paint.player'): 'dingo', S('local.paint.ted'): 'ted'}
COLOURS = {0: (0xE3, 'bright magenta (the four monsters)'), 1: (0xFF, 'bright white (Dingo)'),
           2: (0x1F, 'bright cyan (Ted)')}
COLOUR_NOTE = ('monsters bright magenta, Dingo bright white, Ted bright cyan: one colour per figure type, the sprite palette '
               'blocks 0, 1, 2 (the game painted monsters 0x43 bright magenta and Dingo and Ted 0x47 bright white)')
HOOK_CODE = ('e_mon', 'e_dingo', 'e_walk', 'e_ted', 'e_commit', 'e_exit')
GHOST = (160, 0)                        # not-address: the dummy old place a spawning figure's first plot erases (x, y)
STACKWIN = 0x20                         # not-address: stack bytes below the return that the code after it pushes flags to (popped, then overwritten)
PLOT_AT = (1, 400, 1500, 4000, 9000, 20000, 33000, 45000)    # not-address: plot counts at which a state is kept


def load_profile():
    return enginekit.load_profile('dingo')


class Patch:
    name = 'Dingo figures -> hardware sprites over the XOR figures (RAM hole hooks, no alt ROM)'
    hook_page_data = b''
    uses_printer_buffer = False

    def __init__(self, prof=None, hooks=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.hooks = bytes.fromhex(h['hooks']) if hooks is None else hooks
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.extra_banks = {}
        self.altrom = None
        self.slot1 = None
        self.tail_addr = None
        self.sites = []
        self.omit = set()                           # site kinds left unpatched (the negative controls)

    def new_sites(self):
        """[(address, new bytes)] of every patched site (no snapshot needed)."""
        out = []
        for a, (_r, kind, sym) in SITE_KINDS.items():
            if kind in self.omit:
                continue
            op = 0xCD if a in (COMMIT, LEAVE) else 0xC3
            code = bytes([op]) + self.syms[sym].to_bytes(2, 'little')
            if a in (PLOT_P, PLOT_T):
                code += b'\x00'                     # the 4-byte LD BC,(nn): JP and a NOP the hook never runs
            out.append((a, code))
        if 'paint' not in self.omit:
            out += [(a, b'\xBE') for a in STORES]   # LD (HL),A -> CP (HL): 7 T, the same access
        return out

    def psite(self):
        """{address: byte} of the patched game's code: the sites and the hooks."""
        d = {a + k: v for a, new in self.new_sites() for k, v in enumerate(new)}
        d.update({SCRATCH + k: v for k, v in enumerate(self.hooks)})
        return d

    def apply(self, snap):
        if not is_dingo(snap):
            raise ValueError('Not the supported Dingo snapshot')
        if len(self.hooks) > SCRATCH_SIZE:
            raise ValueError('hooks are %d bytes, scratch.area holds %d' % (len(self.hooks), SCRATCH_SIZE))
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        sites = []
        for a, new in self.new_sites():
            old = sitetable.read(snap, a, len(new))
            if len(new) == 1 and old != b'\x77':
                raise ValueError('paint store %04X is %s, expected LD (HL),A' % (a, old.hex()))
            sites.append((a, old, new))
            ram[a - ROM:a - ROM + len(new)] = new
        self.sites = sites
        ram[SCRATCH - ROM:SCRATCH - ROM + len(self.hooks)] = self.hooks
        n = hwaddr.BANK_SIZE
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.tail_place = None


def build(source, destination):
    from . import z80tonex as zt
    p = Patch()
    zt.convert(str(source), str(destination), patch=p, quiet=True)
    return p


# ---------------------------------------------------------------------------------------------------------------
# The Next side and the independent model
# ---------------------------------------------------------------------------------------------------------------

class NextState:
    def __init__(self, hooks=b''):
        self.nr = {7: 0, 0x15: 1}
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.patp = 0
        self.ports = []
        self.sel = 0
        self.scratch = bytearray(hooks.ljust(SCRATCH_SIZE, b'\0'))     # the hooks' bytes: code, shadow table, flags

    def copy(self):
        q = NextState()
        q.nr, q.attr, q.pat = dict(self.nr), [list(a) for a in self.attr], bytearray(self.pat)
        q.patp, q.sel, q.scratch = self.patp, self.sel, bytearray(self.scratch)
        return q

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % hwaddr.BANK_SIZE] = val
            self.patp += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80) and bool(self.nr.get(0x15, 0) & 1)

    def shown(self):
        return [i for i in range(128) if self.visible(i)]

    def pixels(self, i, problems=None):
        """{(x, y): palette block} of sprite i's ink in ULA coordinates, clipped to the screen."""
        out = {}
        a0, a1, a2, a3, a4 = self.attr[i]
        if not self.visible(i):
            return out
        if not (a3 & 0x40 and a4 & 0x80):
            if problems is not None:
                problems.append('sprite %d is not a 4-bit sprite' % i)
            return out
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            for k in range(8):
                b = self.pat[base + j * 8 + k]
                for n, v in ((0, b >> 4), (1, b & 15)):
                    if v:
                        if v != 1 and problems is not None:
                            problems.append('sprite %d pixel index %d' % (i, v))
                        if 0 <= y + j < 192 and 0 <= x + 2 * k + n < 256:
                            out[(x + 2 * k + n, y + j)] = a2 >> 4
        return out


def screen_xy(a):
    return ((a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38))


def screen_addr(x, y):
    """The screen byte holding pixel (x, y)."""
    return hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3


def footprint(x, y):
    """The screen bytes a 16 x 16 figure at pixel (x, y) can touch: 3 columns, 16 rows."""
    return {screen_addr(min(255, (x >> 3 << 3) + 8 * k), min(191, y + r)) for k in range(3) for r in range(16)}


def layer_pixels(layer):
    out = set()
    for a, m in layer.items():
        x, y = screen_xy(a)
        for k in range(8):
            if m >> (7 - k) & 1:
                out.add((x + k, y))
    return out


def expected_entry(get, kind, rec=None):
    """The shadow entry a plot of this figure must leave, from the game's own variables (independent of the hook's code):
    -> (index, [flag, X, Y, attribute 2, pattern, source low, source high])."""
    w = lambda a: get(a) | get(a + 1) << 8
    if kind == 'monster':
        i = (rec - TABLE) // RECSZ
        x, y = get(rec + 2), get(rec + 3)
        v = (1 if get(rec + 6) else 0) | (2 if get(rec + 5) else 0) | (4 if get(rec + 7) == 1 else 0)
        src, pat, blk = GFX_M + 384 * v, v, 0                       # not-address: 8 shifts x 48 bytes a variant
        v0 = (1 if get(rec + 9) else 0) | (2 if get(rec + 8) else 0) | (4 if get(rec + 20) == 1 else 0)
        same = get(rec + 7) == 2 and v == v0 and (x, y) == (get(rec + 10), get(rec + 11))
    elif kind in ('dingo', 'walk-in'):
        i = 4
        same = False
        x, y = get(VD + 2), get(VD + 3)
        if kind == 'dingo':
            x &= 0xFE                                               # an odd shift draws the even image
        v = get(VD) + 4 * get(VD + 1)
        src, pat, blk = GFX_D + 192 * v, 8 + v, 1                   # not-address: 4 shifts x 48 bytes a variant
    else:
        i = 5
        x, y = get(VT + 1), get(VT + 2)
        same = (x, y) == GHOST                                      # Ted leaving: the dummy new place, hidden
        v = get(VT + 3)
        src, pat, blk = GFX_T + 384 * v, 24 + v, 2
    X = x + 32
    return i, [0 if same else 1, X & 255, (y + 32) & 255, (blk << 4) | (X >> 8), pat, src & 255, src >> 8]


def pattern_of(get, src):
    """The 128 pattern bytes of the picture at src: 16 rows, the first two of three bytes, a 1 bit = ink index 1."""
    out = bytearray()
    for r in range(16):
        for k in range(2):
            b = get(src + 3 * r + k)
            for n in range(4):
                out.append((0x10 if b >> (7 - 2 * n) & 1 else 0) | (1 if b >> (6 - 2 * n) & 1 else 0))
    return bytes(out)


# ---------------------------------------------------------------------------------------------------------------
# One event: original and patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get = get
        self.ov = {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= ROM:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: site bytes patched, the hooks' bytes (code, shadow table, flags) from the Next state."""

    def __init__(self, get, psite, ns):
        _Ov.__init__(self, get)
        self.psite, self.ns, self.romw = psite, ns, 0

    def __getitem__(self, a):
        if SCRATCH <= a < SCRATCH + SCRATCH_SIZE:
            return self.ns.scratch[a - SCRATCH]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < ROM:
            self.romw += 1
        elif SCRATCH <= a < SCRATCH + SCRATCH_SIZE:
            self.ns.scratch[a - SCRATCH] = v
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:    # NextReg read: NR 7 reads back the programmed speed
            return self.ns.nr.get(self.ns.sel, 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _run(sim, stop, limit=400000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def event(patch, pc, get, R, ns, psite):
    """The original from the site to the resume point, and the patched code to the same point, from the same state.
    -> (failures, hook T minus the original's)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop = SITE_KINDS[pc][0]
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    p = _OvP(get, psite, ns)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    speed = ns.nr.get(7, 0)
    try:
        reached = _run(sp, stop)
    except Exception as x:                     # a broken hook running away (a negative control)
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, 0
    if not reached:
        fl.append('hook did not reach the resume point')
        return fl, 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            if i == hooklib.R:
                fl.append('R: add %s to the hook\'s delta' % hooklib.r_check(so.registers[i], sp.registers[i]))
            else:
                fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr.get(7, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(7, 0)))
    if ports != ns.ports[n0:]:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[n0:][:3]))
    del ns.ports[n0:]
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        vo = o.ov.get(a, get(a))
        vp = p.ov.get(a, get(a))
        if top - DEAD <= a < top and (a in p.ov or a in o.ov):     # dead stack below the live SP
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    return fl, sp.registers[25] - so.registers[25]


def paint_event(patch, pc, get, R, psite, after=200):
    """A paint routine from its entry to its return, original and patched (stores CP (HL)), then `after` more instructions
    of each: the patched one writes no attribute cell up to the return, everything else is the original's, and the code
    after the return takes the same path with the same registers (the flags the CP leaves are read by nothing).
    -> (failures, cells the original painted)."""
    from .simpool import machine
    Sim = _rw()
    fl = []
    sp0 = R[12]
    ret = get(sp0) | get(sp0 + 1) << 8
    runs = []
    for name in ('o', 'p'):
        mem = _Ov(get) if name == 'o' else _Ov(lambda a, g=get: psite.get(a, g(a)))
        m = machine(Sim, mem, list(R), name)
        m.set_tracer(_Ports(ports=[]))
        n = 0
        while not (m.registers[24] == ret and m.registers[12] == sp0 + 2):
            m.opcodes[m.memory[m.registers[24]]]()
            n += 1
            if n > 4000:
                fl.append('%s paint routine did not return' % name)
                return fl, 0
        cells = {a for a in mem.ov if hwaddr.ATTR <= a <= hwaddr.ATTR_END}
        regs_ret = list(m.registers)
        trace = []
        for _ in range(after):
            trace.append(m.registers[24])
            m.opcodes[m.memory[m.registers[24]]]()
        runs.append((mem, regs_ret, trace, list(m.registers), cells))
    (mo, ro, to, fo, co), (mp, rp, tp, fp, cp) = runs
    if cp:
        fl.append('patched paint routine wrote an attribute cell')
    for i in CMP:
        if i != 1 and i != 15 and ro[i] != rp[i]:
            fl.append('register %d at the return differs' % i)
    if ro[15] != rp[15]:
        fl.append('R differs at the return')
    if to != tp:
        fl.append('the code after the return takes another path (flags read?)')

    for a in set(mo.ov) | set(mp.ov):
        if hwaddr.ATTR <= a <= hwaddr.ATTR_END:
            continue
        if fo[12] - DEAD <= a < fo[12] or sp0 - STACKWIN <= a < sp0 + 2:
            continue
        if mo.ov.get(a, get(a)) != mp.ov.get(a, get(a)):
            fl.append('memory %04X differs after the paint routine' % a)
            break
    return fl, len(co)


# ---------------------------------------------------------------------------------------------------------------
# Verify: the recording, every figure plot, the truth from the plotters' own writes
# ---------------------------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, every=1, progress=None, collect=0):
    """Replay the RZX on the original; an event at every site and at every paint routine; each figure's XOR pixels (the
    plotters' writes while that figure is plotted) against its sprite at every loop head. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    psite = patch.psite()
    SITE = set(SITE_KINDS)
    INTER = set(INTERIORS)
    PAINT_PCS = set(PAINT_ENTRY)
    STORE = set(STORES)
    cnt = collections.Counter()
    states = []
    visible_writes = collections.Counter()

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.reset()

        def reset(h):
            h.ns = NextState(patch.hooks)
            h.lay = collections.defaultdict(dict)
            h.mrec = None
            h.dirty = False
            h.wiped = collections.defaultdict(set)
            h.fp = {}

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            h.reset()
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress and n % 1000 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def get(h, a):
            m = h.mem
            return m.m[a] if hasattr(m, 'm') else m[a]

        def figure(h, pc):
            for lo, hi, f in RANGES:
                if lo <= pc < hi:
                    return h.mrec if f == 'M' else f
            return None

        def on_write(h, a, v, pc, mem):
            if a in psite:
                h.fail('game wrote a patch site', (a,))
            if SCRATCH <= a < SCRATCH + SCRATCH_SIZE:
                h.fail('game wrote the hooks RAM', (a,))
            if hwaddr.ATTR <= a <= hwaddr.ATTR_END:
                if pc in STORE:
                    c['attribute cells written by the original paint stores'] += 1
                return
            if not hwaddr.SCREEN <= a < hwaddr.ATTR:
                return
            old = h.get(a)
            f = h.figure(pc)
            if f is not None:
                d = old ^ v
                if d:
                    L = h.lay[f]
                    L[a] = L.get(a, 0) ^ d
                    if not L[a]:
                        del L[a]
                    h.dirty = True
            else:
                for i, F in h.fp.items():                  # a write in a figure's cells: the ULA's own compositing
                    if a in F:
                        h.wiped[i].add(a)
                for i, L in h.lay.items():                 # another writer replaces the byte: the figure's ink in it is gone
                    if L.pop(a, None):                     # from the screen (the ULA keeps whatever the game made of it)
                        c['writes over figure pixels (the game\'s own compositing)'] += 1
                        h.dirty = True

        def entry_check(h, pc, kind):
            """The shadow entry the plot hook wrote, against the game's own variables."""
            if kind == 'monster':
                rec = h.R[8] << 8 | h.R[9]
                if not TABLE <= rec < TABLE + RECSZ * NREC or (rec - TABLE) % RECSZ:
                    h.fail('monster plot for a record outside the table', (rec,))
                    h.mrec = None
                    return None
                h.mrec = (rec - TABLE) // RECSZ
                return expected_entry(h.get, kind, rec)
            return expected_entry(h.get, kind)

        def before(h, pc):
            if pc in SITE:
                kind = SITE_KINDS[pc][1]
                c[kind] += 1
                cnt[pc] += 1
                want = h.entry_check(pc, kind) if kind in ('monster', 'dingo', 'walk-in', 'ted') else None
                if want is not None:
                    g = h.get
                    new, old = {'monster': lambda r: ((g(r + 2), g(r + 3)), (g(r + 10), g(r + 11))),
                                'dingo': lambda r: ((g(VD + 2), g(VD + 3)), (g(VD + 6), g(VD + 7))),
                                'walk-in': lambda r: ((g(VD + 2), g(VD + 3)), (g(VD + 2), g(VD + 3))),
                                'ted': lambda r: ((g(VT + 1), g(VT + 2)), (g(VT + 4), g(VT + 5)))}[kind](
                        h.R[8] << 8 | h.R[9])
                    h.fp[want[0]] = footprint(*new) | footprint(*old)
                if kind in ('monster', 'dingo', 'ted') and collect and len(states) < collect and \
                        sum(c[k] for k in ('monster', 'dingo', 'ted', 'walk-in')) in PLOT_AT:
                    states.append((list(h.R), bytes(h.get(a) for a in range(65536)), h.ns.copy()))
                if kind in ('commit', 'exit') and collect and len(states) < collect + 8 and \
                        len([s for s in states if s[0][24] == pc]) < 3 and c[kind] in (1, 50, 2000):
                    states.append((list(h.R), bytes(h.get(a) for a in range(65536)), h.ns.copy()))
                fl, t = event(patch, pc, h.get, h.R, h.ns, psite)
                c['hook T (28 MHz, patched minus original)'] += t
                c['hook T %s' % kind] += t
                for k in fl:
                    h.fail('%s: %s' % (kind, k))
                if want is not None and kind != 'walk-in':
                    i, ent = want
                    got = list(h.ns.scratch[i * ESIZE:i * ESIZE + 7])
                    if got != ent:
                        h.fail('%s entry' % kind, (got, ent))
                    else:
                        c['shadow entries checked'] += 1
                if kind == 'exit':
                    h.lay.clear()
                    h.dirty = True
            elif pc in INTER:
                cnt[pc] += 1
            elif pc in PAINT_PCS:
                fl, n = paint_event(patch, pc, h.get, h.R, psite, after=200)
                c['paint routines run on both'] += 1
                c['attribute cells the original paint wrote (not written by the patched code)'] += n
                for k in fl:
                    h.fail('paint %s: %s' % (PAINT_ENTRY[pc], k))
            elif pc in (HEAD, WALKHALT) and h.dirty:
                h.dirty = False
                c['loop heads'] += 1
                if c['loop heads'] % every == 0:
                    h.compare()

        def compare(h):
            c['figure checks'] += 1
            ns = h.ns
            prob = []
            for i in range(NSPR):
                truth = layer_pixels(h.lay.get(i, {}))
                got = ns.pixels(i, prob)
                ghost = {p for p in truth if GHOST[0] <= p[0] < GHOST[0] + 16 and GHOST[1] <= p[1] < GHOST[1] + 16}
                if ghost:                                  # the spawn's XOR at the dummy old place: ULA ink only, as the original;
                    box = lambda q: {p for p in q if not (GHOST[0] <= p[0] < GHOST[0] + 16 and GHOST[1] <= p[1] < GHOST[1] + 16)}
                    truth = box(truth)                     # the figures are compared outside that box while it holds a ghost
                    got = {p: v for p, v in got.items() if p in box(got)}
                    c['spawn ghost pixels left to the ULA'] += len(ghost)
                diff = truth ^ set(got)
                if diff and h.wiped[i] and all(screen_addr(*p) in h.wiped[i] for p in diff):
                    c['figures covered or damaged by the game\'s own overwrites (sprite shows the whole figure)'] += 1
                elif truth != set(got):
                    h.fail('figure %d != sprite' % i, (sorted(truth - set(got))[:3], sorted(set(got) - truth)[:3]))
                elif truth:
                    h.wiped[i].clear()                      # an exact match with the figure on show: nothing to excuse
                    c['sprite pixels compared'] += len(truth)
                    c['figures on show'] += 1
                    want = 0 if i < NREC else (1 if i == 4 else 2)
                    if set(got.values()) != {want}:
                        h.fail('figure %d colour' % i, (sorted(set(got.values())), want))
            for i in range(128):
                if i >= NSPR and ns.visible(i):
                    h.fail('sprite %d shown' % i)
            for k in prob[:3]:
                h.fail('sprite format', (k,))
            c['most sprites on show'] = max(c['most sprites on show'], len(ns.shown()))

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    for a in INTER:
        if cnt[a]:
            c['jump into a patched instruction (%04X)!' % a] += 1
    c['plots'] = c['monster'] + c['dingo'] + c['ted'] + c['walk-in']
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------------------------
# Unit tests: every picture of each figure type, edge positions, every CPU speed, the commit and exit hooks
# ---------------------------------------------------------------------------------------------------------------

def _prep_state(base_ns, shown):
    ns = base_ns.copy()
    ns.ports = []
    for k in range(128):
        ns.attr[k] = [40, 40, 0, 0xC0 | (k & 63), 0x80] if shown and k < NSPR else [0] * 5
    return ns


def _set_entry(ns, i, ent):
    ns.scratch[i * ESIZE:i * ESIZE + len(ent)] = bytes(ent)


def unit_tests(patch, states, neg=True, per=1):
    """The plot hooks over every picture of the game's tables, at the edges, from each CPU speed; the commit and exit hooks
    from captured states with all sprites shown. The expected shadow entries and pixels come from expected_entry and
    pattern_of (independent of the hook's code)."""
    c = collections.Counter()
    psite = patch.psite()
    plots = [s for s in states if s[0][24] in (PLOT_M, PLOT_P, PLOT_T, WALK)]
    for n, (R, mem, ns0) in enumerate(plots[:per]):
        get = mem.__getitem__
        step = 1 if neg else 3
        cases = []
        for rec_i in range(NREC):
            for v in range(0, 8, step):
                for x, y in ((0, 0), (3, 17), (248, 175), (255, 191), (129, 90)):
                    cases.append(('monster', rec_i, v, x, y))
        for v in range(0, 16, step):
            for x, y in ((0, 0), (5, 17), (254, 175), (255, 191)):
                cases += [('dingo', 0, v, x, y), ('walk-in', 0, v, x, y)]
        for v in range(0, 8, step):
            for x, y in ((0, 0), (7, 17), (255, 191)):
                cases.append(('ted', 0, v, x, y))
        for kind, rec_i, v, x, y in cases:
            m = bytearray(mem)
            ns = _prep_state(ns0, shown=(x + y + v) % 2 == 0)
            ns.nr[7] = (x + y + v) % 4
            for k in range(NSPR * ESIZE):
                ns.scratch[k] = 0
            R2 = list(R)
            if kind == 'monster':
                rec = TABLE + RECSZ * rec_i
                m[rec + 2], m[rec + 3] = x, y
                m[rec + 6], m[rec + 5], m[rec + 7] = v & 1, (v >> 1) & 1, 1 if v & 4 else 0
                m[rec + 10], m[rec + 11] = (x + 1) & 255, y             # moved: shown
                m[rec + 9], m[rec + 8], m[rec + 20] = m[rec + 6], m[rec + 5], m[rec + 7]
                R2[8], R2[9], R2[24] = rec >> 8, rec & 255, PLOT_M
            elif kind in ('dingo', 'walk-in'):
                m[VD], m[VD + 1] = v & 3, v >> 2
                m[VD + 2], m[VD + 3] = x, y
                m[VD + 6], m[VD + 7], m[VD + 4], m[VD + 5] = x, y, v & 3, v >> 2     # standing still: shown, as the game draws him
                R2[24] = PLOT_P if kind == 'dingo' else WALK
            else:
                m[VT + 3] = v
                m[VT + 1], m[VT + 2] = x, y
                R2[24] = PLOT_T
            gm = m.__getitem__
            want = expected_entry(gm, kind, rec if kind == 'monster' else None)
            fl, _t = event(patch, R2[24], gm, R2, ns, psite)
            bad = list(fl)
            i, ent = want
            if kind != 'walk-in':
                got = list(ns.scratch[i * ESIZE:i * ESIZE + 7])
                if got != ent:
                    bad.append('entry %s, expected %s' % (got, ent))
            else:                                                      # committed at once
                if ns.attr[i][:2] != [ent[1], ent[2]] or ns.attr[i][3] != 0xC0 | ent[4]:
                    bad.append('sprite %s, expected %s' % (ns.attr[i], ent))
            # the commit shows it: pattern from the live images
            if kind != 'walk-in':
                R3 = list(R)
                R3[24] = COMMIT
                fl2, _t2 = event(patch, COMMIT, gm, R3, ns, psite)
                bad += fl2
                if ent[0]:
                    pat = bytes(ns.pat[ent[4] * 256:ent[4] * 256 + 128])
                    if pat != pattern_of(gm, ent[5] | ent[6] << 8):
                        bad.append('pattern differs from the picture')
                    if ns.attr[i][3] != 0xC0 | ent[4] or ns.attr[i][:3] != [ent[1], ent[2], ent[3]]:
                        bad.append('sprite %s, expected %s' % (ns.attr[i], ent))
                elif ns.visible(i):
                    bad.append('sprite left shown for a covered monster')
            k = 'plot hook %s' % kind
            c[k + (' FAIL!' if bad else ' ok')] += 1
            if bad and c['  example'] < 4:
                c['  example'] += 1
                c['  %s v=%d x=%d y=%d: %s' % (k, v, x, y, str(bad[:2])[:160])] += 1
    # a covered monster: state 2, not moved
    for n, (R, mem, ns0) in enumerate(plots[:per]):
        m = bytearray(mem)
        rec = TABLE
        m[rec + 7] = 2
        m[rec + 10], m[rec + 11] = m[rec + 2], m[rec + 3]
        m[rec + 9], m[rec + 8], m[rec + 20] = m[rec + 6], m[rec + 5], 2
        ns = _prep_state(ns0, shown=True)
        R2 = list(R)
        R2[8], R2[9], R2[24] = rec >> 8, rec & 255, PLOT_M
        fl, _t = event(patch, PLOT_M, m.__getitem__, R2, ns, psite)
        want = expected_entry(m.__getitem__, 'monster', rec)
        bad = fl + ([] if want[1][0] == 0 and ns.scratch[0] == 0 else ['a covered monster is plotted as shown'])
        c['covered monster' + (' FAIL!' if bad else ' ok')] += 1
    # a monster plot for a record outside the table must not write the shadow table
    for n, (R, mem, ns0) in enumerate(plots[:per]):
        ns = _prep_state(ns0, shown=True)
        for k in range(NSPR * ESIZE):
            ns.scratch[k] = 0xA5
        R2 = list(R)
        out = TABLE + RECSZ * NREC + 5
        R2[8], R2[9], R2[24] = out >> 8, out & 255, PLOT_M
        fl, _t = event(patch, PLOT_M, mem.__getitem__, R2, ns, psite)
        bad = fl + ([] if all(ns.scratch[k] == 0xA5 for k in range(NSPR * ESIZE)) else ['shadow table written for an outside record'])
        c['outside record' + (' FAIL!' if bad else ' ok')] += 1
    for pc in (COMMIT, LEAVE):
        have = [s for s in states if s[0][24] == pc][:12]
        if not have:                                  # the recording may not reach it: any plot state with the pc set
            have = [([*R[:24], pc, *R[25:]], mem, ns0) for R, mem, ns0 in plots[:3]]
        for n, (R, mem, ns0) in enumerate(have):
            for speed in range(4):
                ns = _prep_state(ns0, shown=True)
                ns.nr[7] = speed
                for k in range(NSPR):
                    _set_entry(ns, k, (1 if pc == COMMIT and k % 2 == 0 else 0, 40 + k, 50 + k, 0x10 * (k % 3), k, 0, 0x60))
                R2 = list(R)
                R2[24] = pc
                fl, _t = event(patch, pc, mem.__getitem__, R2, ns, psite)
                bad = list(fl)
                if pc == LEAVE:
                    bad += ['sprite %d left shown' % k for k in ns.shown()]
                    if any(ns.scratch[k] for k in range(NSPR * ESIZE)):
                        bad.append('shadow table not cleared')
                else:
                    bad += ['sprite %d: shown %s, planned %s' % (k, ns.visible(k), k % 2 == 0) for k in range(NSPR)
                            if ns.visible(k) != (k % 2 == 0)]
                    bad += ['entry %d not cleared' % k for k in range(NSPR) if ns.scratch[k * ESIZE]]
                k = '%s hook' % SITE_KINDS[pc][1]
                c[k + (' FAIL!' if bad else ' ok')] += 1
                if bad and c['  example'] < 4:
                    c['  example'] += 1
                    c['  %s: %s' % (k, str(bad[:2])[:160])] += 1
    return c


def _broken(patch, sym, new):
    q = copy.copy(patch)
    a = patch.syms[sym] - SCRATCH
    h = bytearray(patch.hooks)
    h[a:a + len(new)] = new
    q.hooks = bytes(h)
    return q


def _broken_at(patch, sym, off, new):
    q = copy.copy(patch)
    a = patch.syms[sym] - SCRATCH + off
    h = bytearray(patch.hooks)
    h[a:a + len(new)] = new
    q.hooks = bytes(h)
    return q


def _bump_r(patch, sym):
    """The hook's R constant (LD A,n before the CALL hlib_r_set) one too many."""
    q = copy.copy(patch)
    h = bytearray(patch.hooks)
    a = patch.hooks.index(bytes((0x3E, 122, 0xCD)), patch.syms[sym] - SCRATCH)
    h[a + 1] += 1
    q.hooks = bytes(h)
    return q


def _omit(patch, kind):
    q = copy.copy(patch)
    q.omit = set(patch.omit) | {kind}
    return q


def negative_patches(patch):
    return [('sprites one row low', _broken(patch, 'neg_y', b'\xC6\x21')),
            ('ink lost in the pattern upload', _broken_at(patch, 'emit8', 8, b'\x3E\x00')),
            ('record bounds check dropped', _broken(patch, 'neg_mon', b'\x00\x00\x00')),
            ('R off by one (commit)', _bump_r(patch, 'e_commit')),
            ('monster plot site not applied', _omit(patch, 'monster')),
            ('Dingo plot site not applied', _omit(patch, 'dingo')),
            ('Ted plot site not applied', _omit(patch, 'ted')),
            ('commit site not applied', _omit(patch, 'commit')),
            ('exit site not applied', _omit(patch, 'exit')),
            ('colour paint left in', _omit(patch, 'paint'))]


# ---------------------------------------------------------------------------------------------------------------
# The whole run
# ---------------------------------------------------------------------------------------------------------------

def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : dingo (four monsters, Dingo and Ted as sprites over the game\'s own XOR plots; colour paint skipped)')
    plain = os.path.join(str(out), name + '.nex')
    conv = zt.convert(str(z80), plain, None, True, quiet=True)
    bad = check(plain, str(z80), None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(str(out), name + '_sprites.nex')
    conv = zt.convert(str(z80), spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, str(z80), patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s  (tail 0x%04X)' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200], conv[1]))
    ok = not bad and not bad2
    say('Colours   : %s' % COLOUR_NOTE)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure checks'] or not c['sprite pixels compared']:
            fails['no figure sprite compared: nothing verified'] = 1
        if c['attribute cells written by the original paint stores'] and not c['paint routines run on both']:
            fails['no paint routine proven'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nm, q in negs:
            nc = verify(q, r, stop=min(quick or 3000, 3000))[0]
            qs = []                                   # the captured states carry the good hooks: put this variant's changed bytes in
            for R_, mem_, ns_ in states:
                ns_ = ns_.copy()
                for j, (g, b) in enumerate(zip(patch.hooks, q.hooks)):
                    if g != b:
                        ns_.scratch[j] = b
                qs.append((R_, mem_, ns_))
            if not any(k.endswith('!') for k in nc) and not any(k.endswith('FAIL!') for k in unit_tests(q, qs, neg=False)):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negs})
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')),
            len(negs) - len(missed), len(negs)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d plots (%d monster, %d Dingo, %d walk-in, %d Ted), %d commits, '
            '%d figure checks, %d sprite pixels, most sprites %d, %d paint routines run on both (%d attribute cells the '
            'original painted, none by the patched code), hook time %.1f T per site (28 MHz) -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['plots'], c['monster'], c['dingo'], c['walk-in'], c['ted'],
                c['commit'], c['figure checks'], c['sprite pixels compared'], c['most sprites on show'],
                c['paint routines run on both'], c['attribute cells the original paint wrote (not written by the patched code)'],
                c['hook T (28 MHz, patched minus original)'] / max(1, c['plots'] + c['commit'] + c['exit']),
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in sorted(c.items()):
            if k.startswith('hook T ') and not k.startswith('hook T ('):
                say('            %s: %.0f T a hook' % (k, v / max(1, c[k[7:]])))
            elif not k.endswith('!') and k not in ('frames', 'segments') and not k.startswith('hook T'):
                say('            %s: %s' % (k, v))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
