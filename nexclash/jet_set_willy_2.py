"""Jet Set Willy II (48K) - engine 'jet_set_willy_2': guardians, arrows and Willy as hardware sprites over the game's own
XOR plots and back buffer (overlay). Facts and decisions: games/jet_set_willy_2.md; hooks: asm/jet_set_willy_2_hooks.asm;
sites: docs/sites/jet_set_willy_2.json.

The game XORs 16 x 16 images into a back buffer (the pixel collision test reads it) and copies the buffer to the ULA once an
update. The draw and erase calls note each figure in a shadow table; the call of the copier commits the table to the sprites
after the copy (a figure whose old image was erased and not drawn again is hidden). The five attribute stores of the figures'
colour paint are NOPs: the scenery cells keep their colours, the colour is the sprite's.
Stage B1: sites, hooks, build and the differential check at the draw call; the other hooks are run by the same check.
"""
import collections
import copy
import hashlib
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, visiblecheck
from .detectors import is_jet_set_willy_2      # noqa: F401  (the registry's detector)

T = sitetable.load('jet_set_willy_2')
S = T.site
DRAW, ERASE, WERASE, WPLOT = S('local.guardian.draw.call'), S('local.guardian.erase.call'), S('local.willy.erase.call'), S('local.willy.plot')
COPY, ROOM, CLEAR = S('local.main.copier.call'), S('local.room.ldir'), S('screen.clear')
PLOTTER, COPIER = S('plotter.entry'), S('copier.entry')
DEATH, OVER = S('local.death.copier.call'), S('local.over.copier.call')
STORES = (S('attr.writer'), S('attr.writer') + 2, S('local.attr.writer.last'), S('local.attr.writer.last') + 2,
          S('local.attr.writer.willy'))
DATA = S('local.scratch.data')
ALT_PAGE = 24                           # not-address: the 8K page (bank 12) behind the alt ROM image
CODE, PAGE_BASE = 0x3000, 0x2000        # not-address: the hooks' origin in the alt ROM and the page's address
FIG_TABLE, FIG_SIZE, EXTRA, BLANK = S('figure.table'), S('figure.size'), S('local.figure.extra'), S('local.gfx.blank')
VCOL, VCLR = S('local.var.column'), S('local.var.colour')
CODE_SIZE = 0x300                       # not-address: the bytes the hooks may take (0x3000-0x32FF, below the register block)
TAB_SIZE = 0x1D5                        # not-address: the tables (0xFD00-0xFED4)
TAB = DATA + 0x7C                      # = KLO of the hooks source (256-aligned)
ROM = hwaddr.BANK_SIZE
NSPR, ESIZE, WILLY_I = 10, 8, 9         # not-address: sprites, bytes of a shadow entry, Willy's entry
SHADOW = TAB + 0x180                    # = SHADOW of the hooks source
CMP = hooklib.CMP_R                     # every register, R included: the hooks keep R
DEAD = 96                               # stack bytes below SP a hook may leave different
# kind: (resume pcs, name, symbol)
SITE_KINDS = {DRAW: ((PLOTTER,), 'gdraw', 'e_gdraw'), ERASE: ((PLOTTER, ERASE + 3), 'gerase', 'e_gerase'),
              WERASE: ((PLOTTER,), 'werase', 'e_werase'), WPLOT: ((WPLOT + 3,), 'wdraw', 'e_wdraw'),
              COPY: ((COPY + 3,), 'copier', 'e_copier'), DEATH: ((DEATH + 3,), 'copier2', 'e_copier'),
              OVER: ((OVER + 3,), 'over', 'e_over'), ROOM: ((ROOM + 3,), 'room', 'e_room'),
              CLEAR: ((CLEAR + 3,), 'clear', 'e_clear')}
NEW_LEN = {DRAW: 3, ERASE: 3, WERASE: 3, WPLOT: 3, COPY: 3, DEATH: 3, OVER: 3, ROOM: 3, CLEAR: 3}
INTERIORS = {a + k: a for a, n in NEW_LEN.items() for k in range(1, n)}
COLOURS = {0: (0x1C, 'bright green (guardians painted 0x44)'), 1: (0x1F, 'bright cyan (painted 0x45)'),
           2: (0xFC, 'bright yellow (painted 0x46)'), 3: (0xFF, 'bright white (the other guardians and Willy)')}
COLOUR_NOTE = ('one colour per figure type, sprite palette blocks 0-3: guardians keep the ink they were painted with '
               '(green, cyan, yellow), guardians drawn with colour byte 0x07 or 0x00 and Willy bright white')


def load_profile():
    return enginekit.load_profile('jet_set_willy_2')


class Patch:
    name = 'Jet Set Willy II figures -> hardware sprites over the XOR plots and back buffer (RAM hole hooks, no alt ROM)'
    hook_page_data = b''
    uses_printer_buffer = False

    def __init__(self, prof=None, hooks=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.hooks = bytes.fromhex(h['hooks']) if hooks is None else hooks
        self.tab = bytes.fromhex(h['tab'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.tail_addr = None
        if len(self.hooks) > CODE_SIZE:
            raise ValueError('hooks are %d bytes (the alt ROM page holds %d)' % (len(self.hooks), CODE_SIZE))
        self.regblock = CODE + len(self.hooks)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (CODE, self.regblock + 20)      # the bytes the build puts over Sinclair's ROM (the rest is the whole image)
        from .build import rom48
        page = bytearray(rom48()[0x2000:0x4000])    # not-address: the ROM half copied into the page (offsets in the ROM image)
        page[CODE - PAGE_BASE:CODE - PAGE_BASE + len(self.hooks)] = self.hooks
        self.page = bytes(page)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}
        self.sites = []
        self.omit = set()                           # site kinds left unpatched (the negative controls)

    def new_sites(self):
        """[(address, new bytes)] of every patched site (no snapshot needed)."""
        out = []
        for a, (_r, kind, sym) in SITE_KINDS.items():
            if kind in self.omit:
                continue
            op = 0xCC if a == ERASE else 0xCD if a in (DRAW, WERASE, COPY, DEATH, OVER) else 0xC3
            code = bytes([op]) + self.syms[sym].to_bytes(2, 'little')
            out.append((a, code))
        if 'paint' not in self.omit:
            out += [(a, b'\x00') for a in STORES]   # LD (HL),A / LD (DE),A -> NOP
        return out

    def psite(self):
        """{address: byte} of the patched game's code: the sites (the hooks live in the Next state)."""
        return {a + k: v for a, new in self.new_sites() for k, v in enumerate(new)}

    def apply(self, snap):
        if not is_jet_set_willy_2(snap):
            raise ValueError('Not the supported Jet Set Willy II snapshot')
        if len(self.hooks) > CODE_SIZE or len(self.tab) != TAB_SIZE:
            raise ValueError('hooks are %d bytes, tables %d' % (len(self.hooks), len(self.tab)))
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        sites = []
        for a, new in self.new_sites():
            old = sitetable.read(snap, a, len(new))
            if len(new) == 1 and old not in (b'\x77', b'\x12'):
                raise ValueError('paint store %04X is %s, expected LD (HL),A / LD (DE),A' % (a, old.hex()))
            sites.append((a, old, new))
            ram[a - ROM:a - ROM + len(new)] = new
        self.sites = sites
        ram[TAB - ROM:TAB - ROM + len(self.tab)] = self.tab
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
    def __init__(self, hooks=b'', tab=b''):
        self.nr = {7: 0, 0x15: 1}
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.patp = 0
        self.nrlog = []
        self.nbytes = 0
        self.ports = []
        self.sel = 0
        self.hm = bytearray(65536)                  # the hooks' bytes: code, tables, shadow table, flags
        self.hm[CODE:CODE + len(hooks)] = hooks            # the alt ROM: read only
        self.hm[TAB:TAB + len(tab)] = tab

    def copy(self):
        q = NextState()
        q.nr, q.attr, q.pat = dict(self.nr), [list(a) for a in self.attr], bytearray(self.pat)
        q.patp, q.sel, q.hm = self.patp, self.sel, bytearray(self.hm)
        q.nbytes = self.nbytes
        return q

    def nextreg(self, reg, val):
        self.nr[reg] = val
        self.nrlog.append((reg, val))
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % hwaddr.BANK_SIZE] = val
            self.patp += 1
            self.nbytes += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
            self.nr[0x34] = val & 0x7F
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80) and bool(self.nr.get(0x15, 0) & 1)

    def shown(self):
        return [i for i in range(128) if self.visible(i)]

    def pixels(self, i, problems=None):
        """{(x, y): palette block} of sprite i's ink in ULA coordinates, clipped to the screen and the play area."""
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
                        if 0 <= y + j < 128 and 0 <= x + 2 * k + n < 256:     # the clip window: rows 0-127
                            out[(x + 2 * k + n, y + j)] = a2 >> 4
        return out

    def entry(self, i):
        return list(self.hm[SHADOW + i * ESIZE:SHADOW + i * ESIZE + 7])


def image_pixels(get, src, x, y):
    """The ink of the 16 x 16 image at src (16 rows x 2 bytes) placed at (x, y), clipped to the play area."""
    out = set()
    for r in range(16):
        for k in range(2):
            b = get(src + 2 * r + k)
            for n in range(8):
                if b >> (7 - n) & 1 and 0 <= y + r < 128 and 0 <= x + 8 * k + n < 256:
                    out.add((x + 8 * k + n, y + r))
    return out


def expected_guardian(get, iy):
    """The shadow entry the draw call must leave, from the game's own record (independent of the hook's code):
    -> (index, [flag, X, Y, attribute 2, source low, source high])."""
    i = 8 if iy == EXTRA else (iy - FIG_TABLE) // FIG_SIZE
    col, y2, clr = get(iy + 15), get(iy + 13), get(iy + 16) & 0x7F
    src = get(iy + 11) | get(iy + 12) << 8
    X = col * 8 + 32
    blk = clr - 0x44 if 0x44 <= clr <= 0x46 else 3
    return i, [0 if src == BLANK else 1, X & 255, (y2 // 2 + 32) & 255, (blk << 4) | (X >> 8), src & 255, src >> 8]


# ---------------------------------------------------------------------------------------------------------------
# One event: original and patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------------------------

def _hookmem(a, n_code=0, n_tab=0):
    return CODE <= a < CODE + CODE_SIZE or TAB <= a < TAB + TAB_SIZE


def _hookram(a):
    return TAB <= a < TAB + TAB_SIZE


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
    """The patched machine: site bytes patched, the hooks' bytes (code, tables, shadow table) from the Next state."""

    def __init__(self, get, psite, ns):
        _Ov.__init__(self, get)
        self.psite, self.ns, self.romw = psite, ns, 0

    def __getitem__(self, a):
        if _hookmem(a):
            return self.ns.hm[a]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < ROM:
            self.romw += 1
        elif _hookram(a):
            self.ns.hm[a] = v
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


def _run(sim, stops, limit=600000, ns=None):
    """Step to a stop address. -> (reached, T): T at 3.5 MHz-equivalent time (an instruction run while the hooks hold 28 MHz
    counts an eighth)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    t = 0.0
    while R[24] not in stops:
        t0 = R[25]
        fast = ns is not None and ns.nr.get(7, 0) == 3
        ops[mem[R[24]]]()
        t += (R[25] - t0) / 8.0 if fast else R[25] - t0
        n += 1
        if n > limit:
            return False, t
    return True, t


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def event(patch, pc, get, R, ns, psite):
    """The original from the site to the resume point, and the patched code to the same point, from the same state.
    -> (failures, hook T minus the original's, at 3.5 MHz-equivalent time)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stops = set(SITE_KINDS[pc][0])
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    ok, to = _run(so, stops)
    if not ok:
        fl.append('original did not reach the resume point')
    p = _OvP(get, psite, ns)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    speed = ns.nr.get(7, 0)
    try:
        reached, tp = _run(sp, stops, ns=ns)
    except Exception as x:                     # a broken hook running away (a negative control)
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, 0
    if not reached:
        fl.append('hook did not reach the resume point')
        return fl, 0
    if so.registers[24] != sp.registers[24]:
        fl.append('resume points differ: original %04X, patched %04X' % (so.registers[24], sp.registers[24]))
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
    if ports != ns.ports[n0:] and SITE_KINDS[pc][1] not in ('copier', 'copier2', 'over', 'room', 'clear'):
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
    return fl, tp - to


def footprint(get, src, col, y2):
    """The attribute cells holding ink of the image at src drawn at column col, row 2 x y = y2 (play area only)."""
    return {hwaddr.ATTR + (y // 8) * 32 + x // 8 for x, y in image_pixels(get, src, col * 8, y2 // 2)}


def paint_event(patch, ret, get, R, ns, psite, foot):
    """A plot from its call to its return, original and patched, from the same state: the patched code writes no attribute
    cell, every other byte, register and R equal (the stores are NOPs of the same length). -> (failures, cells of the figure's
    ink checked, of those cells the original painted, attribute cells the original wrote, cells the patched code wrote)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    fl = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=[]))
    ok, _t = _run(so, {ret}, 30000)    # not-address: instruction budget of the unit case
    ns2 = ns.copy()
    p = _OvP(get, psite, ns2)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns2.nextreg)
    sp.set_tracer(_Ports(ns=ns2))
    try:
        ok2, _t = _run(sp, {ret}, 30000, ns2)    # not-address: instruction budget of the unit case
    except Exception as x:
        return ['patched run crashed: %s' % str(x)[:60]], 0, 0, 0, 0
    if not ok or not ok2:
        return ['a plot did not reach its return'], 0, 0, 0, 0
    wo = {a for a in o.ov if hwaddr.ATTR <= a <= hwaddr.ATTR_END}
    wp = {a for a in p.ov if hwaddr.ATTR <= a <= hwaddr.ATTR_END}
    co = {a for a in wo if o.ov[a] != get(a)}
    cp = {a for a in wp if p.ov[a] != get(a)}
    if wp:
        fl.append('patched code wrote %d attribute cells' % len(wp))
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d at the return: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        if hwaddr.ATTR <= a <= hwaddr.ATTR_END or (top - DEAD <= a < top):
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X differs after the plot' % a)
            break
    return fl, len(foot), len(co & foot), len(wo), len(cp & foot) + len(wp - foot)


# ---------------------------------------------------------------------------------------------------------------
# The checks the verify and the unit tests share
# ---------------------------------------------------------------------------------------------------------------

def entry_failures(ns, get, kind, R):
    """The shadow entry a draw hook left, against the game's own record or the plotter's registers (no hook code involved)."""
    if kind == 'gdraw':
        i, ent = expected_guardian(get, R[10] << 8 | R[11])
    elif kind == 'wdraw':
        i = WILLY_I
        src = R[4] << 8 | R[5]
        X = get(VCOL) * 8 + 32
        ent = [1, X & 255, ((R[9] >> 1) + 32) & 255, 0x30 | (X >> 8), src & 255, src >> 8]
    else:
        return []
    got = ns.entry(i)
    bad = (got[0] != 0) if not ent[0] else ([got[0], got[1], got[2], got[3], got[5], got[6]] != ent)
    return ['%s entry %s, wanted %s' % (kind, got, ent)] if bad else []


def commit_failures(ns, shadow, get, c=None):
    """After a commit: every flagged shadow entry shows the sprite whose pixels are the image's ink in its colour, every other
    sprite is hidden. shadow = the entries before the commit."""
    fl = []
    prob = []
    for i, ent in enumerate(shadow):
        if not ent[0]:
            if ns.visible(i):
                fl.append('hidden entry %d is shown' % i)
            continue
        src = ent[5] | ent[6] << 8
        x, y = ent[1] + (ent[3] & 1) * 256 - 32, ent[2] - 32
        truth = image_pixels(get, src, x, y)
        got = ns.pixels(i, prob)
        if c is not None:
            c['sprite pixels compared'] += len(truth)
            c['figures on show'] += 1
        if set(got) != truth:
            fl.append('sprite %d != image: %s %s' % (i, sorted(truth - set(got))[:2], sorted(set(got) - truth)[:2]))
        elif got and set(got.values()) != {ent[3] >> 4}:
            fl.append('sprite %d colour %s, entry %d' % (i, sorted(set(got.values())), ent[3] >> 4))
    for i in range(128):
        if i >= NSPR and ns.visible(i):
            fl.append('sprite %d shown' % i)
    fl += ['sprite format: %s' % k for k in prob[:2]]
    if c is not None:
        c['most sprites on show'] = max(c['most sprites on show'], len(ns.shown()))
    return fl


# ---------------------------------------------------------------------------------------------------------------
# Verify: the recording, an event at every hook site (registers, memory, shadow entry, sprite pixels at the commit), the plots
# from call to return on a sample (the attribute cells of the colour paint), the attribute reads
# ---------------------------------------------------------------------------------------------------------------

STORE_PCS = set(STORES)
PAINT_STRIDE = 48                       # not-address: every 48th plot after the first 20 of a kind runs from call to return
ATTR_SET = frozenset(range(hwaddr.ATTR, hwaddr.ATTR_END + 1))
WCELL = S('local.willy.cell.call')


def verify(patch, rzx_path, stop=None, every=1, progress=None, collect=0):
    """Replay the RZX on the original; at every site the original and the patched code run from the same state and are
    compared (registers incl. R, memory, port writes); the draw call's shadow entry against the game's own record; at the
    commit each flagged entry's sprite pixels against the image's ink; on a sample every plot from call to return on both.
    -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    psite = patch.psite()
    SITE = set(SITE_KINDS)
    INTER = set(INTERIORS)
    cnt = collections.Counter()
    states = []
    RET = {DRAW: DRAW + 3, ERASE: ERASE + 3, WERASE: WERASE + 3, WCELL: WCELL + 3}

    class H:
        read_filter = (0, ATTR_SET)

        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.fc = collections.Counter()
            h.ft = h.fu = 0.0
            h.painted = set()
            h.reset()

        def reset(h):
            h.ns = NextState(patch.hooks, patch.tab)

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            h.reset()
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            for k, v in h.fc.items():
                c['most %s calls in a frame' % k] = max(c['most %s calls in a frame' % k], v)
            c['frame hook T max'] = max(c['frame hook T max'], h.ft)
            c['frame upload bytes max'] = max(c['frame upload bytes max'], h.fu)
            h.fc.clear()
            h.ft = h.fu = 0.0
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

        def on_write(h, a, v, pc, mem):
            if a in psite:
                h.fail('game wrote a patch site', (a,))
            if _hookram(a):
                h.fail('game wrote the hooks RAM', (a,))
            if hwaddr.ATTR <= a <= hwaddr.ATTR_END:
                if pc in STORE_PCS:
                    h.painted.add(a)
                    c['attribute cells stored by the colour paint'] += 1
                else:
                    h.painted.discard(a)

        def on_read(h, a, pc, mem):
            if a == pc:
                return
            c['attribute reads at %04X' % pc] += 1
            if a in h.painted:
                c['attribute reads of a figure-painted cell at %04X' % pc] += 1

        def sample(h, kind):
            n = c['plots ' + kind] = c['plots ' + kind] + 1
            return n <= 20 or n % PAINT_STRIDE == 0

        def before(h, pc):
            if pc == WCELL:
                if h.sample('willy cell routine'):
                    h.paint(pc, footprint(h.get, h.R[4] << 8 | h.R[5], h.get(VCOL), h.R[9]))
                return
            if pc in SITE:
                kind = SITE_KINDS[pc][1]
                g = h.get
                R = h.R
                cnt[pc] += 1
                if kind == 'gerase' and R[1] & 0x40 == 0:       # CALL Z not taken: the hook is not entered
                    c['erase call not taken'] += 1
                    return
                c[kind] += 1
                h.fc[kind] += 1
                if kind in ('gdraw', 'gerase', 'werase') and h.sample(kind):
                    h.paint(pc, footprint(g, R[4] << 8 | R[5], g(VCOL), R[9]))
                if kind == 'gdraw':
                    iy = R[10] << 8 | R[11]
                    if iy != EXTRA and ((iy - FIG_TABLE) % FIG_SIZE or not 0 <= iy - FIG_TABLE < FIG_SIZE * 8):
                        h.fail('draw for a record outside the table', (iy,))
                        return
                if collect and sum(1 for s in states if s[0][24] == pc) < 3 and c[kind] in (1, 50, 2000):
                    states.append((list(R), bytes(g(a) for a in range(65536)), h.ns.copy()))
                shadow = [h.ns.entry(i) for i in range(NSPR)] if kind in ('copier', 'copier2') else None
                nb = h.ns.nbytes
                fl, t = event(patch, pc, g, R, h.ns, psite)
                c['hook T (3.5 MHz-equivalent, patched minus original)'] += t
                c['hook T %s' % kind] += t
                h.ft += t
                for k in fl:
                    h.fail('%s: %s' % (kind, k))
                if kind in ('gdraw', 'wdraw'):
                    k = entry_failures(h.ns, g, kind, R)
                    if k:
                        h.fail('%s entry' % kind, (k[0],))
                    else:
                        c['shadow entries checked'] += 1
                elif kind in ('gerase', 'werase'):
                    i = WILLY_I if kind == 'werase' else expected_guardian(g, R[10] << 8 | R[11])[0]
                    if h.ns.entry(i)[0] != 0:
                        h.fail('%s flag not cleared' % kind)
                elif kind in ('room', 'clear', 'over'):
                    if any(h.ns.entry(i)[0] for i in range(NSPR)) or h.ns.shown():
                        h.fail('%s: a figure is still shown' % kind)
                elif kind in ('copier', 'copier2'):
                    u = h.ns.nbytes - nb
                    c['pattern bytes uploaded'] += u
                    c['pattern uploads'] += u // 128
                    c['most pattern uploads in a commit'] = max(c['most pattern uploads in a commit'], u // 128)
                    h.fu += u
                    for k in commit_failures(h.ns, shadow, g, c):
                        h.fail('commit', (k,))
                    c['commit checks'] += 1
            elif pc in INTER:
                cnt[pc] += 1

        def paint(h, pc, foot):
            fl, n_foot, n_orig, n_wo, n_wp = paint_event(patch, RET[pc], h.get, h.R, h.ns, psite, foot)
            c['plots run from call to return, original and patched'] += 1
            c['visible colour cells checked (cells of the figure ink)'] += n_foot
            c['cells of those the original painted'] += n_orig
            c['attribute cells the original wrote (changed or not)'] += n_wo
            c['attribute cells the patched code wrote'] += n_wp
            for k in fl:
                h.fail('paint %04X: %s' % (pc, k))

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    for a in INTER:
        if cnt[a]:
            c['jump into a patched instruction (%04X)!' % a] += 1
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------------------------
# Unit tests and negative controls: what the recording does not reach
# ---------------------------------------------------------------------------------------------------------------

POOL = 0x9000                           # not-address: where the unit tests put their images (any RAM; the case's memory is a copy)
NPOOL = 300                             # not-address: more images than the 128 patterns
FIGS = [FIG_TABLE + FIG_SIZE * k for k in range(8)] + [EXTRA]


def _case(patch, st, pc, mod=None, entries=None, shown=None):
    """One synthetic event from a captured state: mod(m, R) edits memory and registers, entries = {i: entry bytes} the shadow
    table holds, shown = sprite numbers the Next shows. -> (failures, ns, T, R, m)."""
    R0, mem, ns0 = st
    m = bytearray(mem)
    R = list(R0)
    R[24] = pc
    ns = ns0.copy()
    ns.hm[CODE:CODE + CODE_SIZE] = bytes(CODE_SIZE)
    ns.hm[CODE:CODE + len(patch.hooks)] = patch.hooks
    if entries is not None:
        for i in range(NSPR):
            ns.hm[SHADOW + i * ESIZE:SHADOW + i * ESIZE + ESIZE] = bytes(ESIZE)
        for i, e in entries.items():
            ns.hm[SHADOW + i * ESIZE:SHADOW + i * ESIZE + len(e)] = bytes(e)
    for i in (shown or ()):
        ns.nextreg(0x34, i)
        ns.nextreg(0x38, 0xC0)
        ns.nextreg(0x39, 0x80)
    if mod:
        mod(m, R)
    fl, t = event(patch, pc, m.__getitem__, R, ns, patch.psite())
    return fl, ns, t, R, m


def _image(m, k, rng):
    a = POOL + 32 * k
    m[a:a + 32] = bytes(rng.randrange(256) for _ in range(32))
    return a


def unit_tests(patch, states, neg=True, per=1):
    """The draw hooks over every record slot, column, row and colour byte; the erase, room, clear, game-over and death hooks
    with figures on show; the cache over many commits and more images than patterns; the setup routine.
    -> Counter (keys ending 'FAIL!' are failures)."""
    import random
    c = collections.Counter()
    rng = random.Random(35)
    by = collections.defaultdict(list)
    for st in states:
        by[st[0][24]].append(st)

    def note(name, fls):
        c[name + ' cases'] += 1
        if fls:
            c[name + ' FAIL!'] += 1
            if c[name + ' FAIL!'] == 1:
                c['  first failure of %s: %s' % (name, str(fls[0])[:150])] = 0

    if not all(by[a] for a in (DRAW, WPLOT, COPY, ROOM, CLEAR, WERASE)):
        c['captured states missing FAIL!'] += 1
        return c
    cols, ys = (0, 1, 27, 28, 31), (0, 17, 111, 127)
    clrs = (0x44, 0x45, 0x46, 0x47, 0x07, 0x00, 0xC5, 0x42)
    if per > 1:
        cols, ys, clrs = (0, 28, 31), (0, 127), (0x44, 0xC5, 0x07)
    st = by[DRAW][0]
    for iy in FIGS:
        for col in cols:
            for y in ys:
                for clr in clrs:
                    blank = (col + y) % 7 == 0

                    def mod(m, R, iy=iy, col=col, y=y, clr=clr, blank=blank):
                        src = BLANK if blank else _image(m, rng.randrange(NPOOL), rng)
                        m[iy + 11], m[iy + 12], m[iy + 13], m[iy + 15], m[iy + 16] = src & 255, src >> 8, 2 * y, col, clr
                        m[VCOL], m[VCLR] = col, clr
                        R[4], R[5], R[8], R[9], R[10], R[11] = src >> 8, src & 255, 0x5E + (2 * y) // 256, (2 * y) & 255, iy >> 8, iy & 255
                    fl, ns, t, R, m = _case(patch, st, DRAW, mod, entries={4: [1] * 7})
                    fl += entry_failures(ns, m.__getitem__, 'gdraw', R)
                    note('guardian draw (slot, column, row, colour byte)', fl)
    st = by[WPLOT][0]
    for col in cols:
        for y in ys:
            def mod(m, R, col=col, y=y):
                src = _image(m, rng.randrange(NPOOL), rng)
                m[VCOL] = col
                R[4], R[5], R[8], R[9] = src >> 8, src & 255, 0x5E, (2 * y) & 255
            fl, ns, t, R, m = _case(patch, st, WPLOT, mod)
            fl += entry_failures(ns, m.__getitem__, 'wdraw', R)
            note('Willy draw (column, row)', fl)
    every = {k: [1, 40, 60, 0, 0, 0x90, 0] for k in range(NSPR)}
    for pc, nm in ((ERASE, 'guardian erase'), (WERASE, 'Willy erase')):
        s2 = (by[ERASE] or by[DRAW])[0] if pc == ERASE else by[WERASE][0]
        for iy in (FIGS if pc == ERASE else (None,)):
            def mod(m, R, iy=iy):
                if iy is not None:
                    R[10], R[11] = iy >> 8, iy & 255
                R[1] |= 0x40                               # Z set: the CALL Z is taken
            i = WILLY_I if iy is None else (8 if iy == EXTRA else (iy - FIG_TABLE) // FIG_SIZE)
            fl, ns, t, R, m = _case(patch, s2, pc, mod, entries=every)
            if ns.entry(i)[0] != 0 or any(ns.entry(k)[0] != 1 for k in range(NSPR) if k != i):
                fl.append('erase did not clear exactly entry %d' % i)
            note(nm, fl)
    for pc, nm, s2 in ((ROOM, 'room load', by[ROOM][0]), (CLEAR, 'screen clear', by[CLEAR][0]), (OVER, 'game-over copy', by[COPY][0])):
        fl, ns, t, R, m = _case(patch, s2, pc, None, entries=every, shown=range(NSPR))
        if any(ns.entry(k)[0] for k in range(NSPR)) or ns.shown():
            fl.append('a figure is still shown or flagged')
        note(nm + ' with every figure on show', fl)
    # commits (the death frame's copy and the main loop's): random figures, the cache carried over many commits
    s0 = by[COPY][0]
    mem0 = bytearray(s0[1])
    for k in range(NPOOL):
        _image(mem0, k, rng)
    for pc, nm in ((DEATH, 'death-frame commit'), (COPY, 'main commit')):
        st3 = (s0[0], bytes(mem0), s0[2])
        for r in range(40 if per > 1 else 220):
            n = rng.choice((1, 3, 6, 9, 10))
            ents = {}
            for j in range(n):
                kk = rng.randrange(NPOOL if r % 3 else 24)
                a = POOL + 32 * kk
                ents[j] = [1, rng.randrange(256), rng.randrange(32, 160), rng.randrange(4) << 4 | rng.randrange(2), 0, a & 255, a >> 8]
            fl, ns, t, R, m = _case(patch, st3, pc, None, entries=ents)
            sh = [ents.get(j, [0] * 7) for j in range(NSPR)]
            fl += commit_failures(ns, sh, m.__getitem__)
            note(nm + ' (random figures, cache over many commits)', fl)
            st3 = (st3[0], st3[1], ns)
    note('setup routine', setup_failures(patch))
    return c


def setup_failures(patch):
    """The loader stub's setup code run on its own: palette entries, clip window, every sprite hidden, sprites on."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    mem = bytearray(65536)
    a = patch.setup_call
    mem[a:a + len(patch.stub_extra)] = patch.stub_extra
    mem[0xFEFE], mem[0xFEFF] = 0xF0, 0xFF    # not-address: scratch stack of the unit case (simulator only)
    R = [0] * 28
    R[12] = 0xFEFE    # not-address: scratch stack of the unit case (simulator only)
    R[24] = a
    ns = NextState()
    sim = machine(Sim, mem, R, 'setup')
    install(sim, ns.nextreg)
    sim.set_tracer(_Ports(ns=ns))
    ok, _t = _run(sim, {0xFFF0}, 5000)    # not-address: stop address of the unit case (simulator only)
    if not ok:
        return ['setup did not return']
    fl = []
    pal, idx, clip = {}, 0, []
    for r, v in ns.nrlog:
        if r == 0x40:
            idx = v
        elif r == 0x41:
            pal[idx] = v
        elif r == 0x19:
            clip.append(v)
    for blk, (val, _nm) in COLOURS.items():
        if pal.get(blk * 16 + 1) != val:
            fl.append('palette entry %d is %s, wanted %02X' % (blk * 16 + 1, pal.get(blk * 16 + 1), val))
    if clip != [0, 255, 0, 127]:
        fl.append('clip window %s' % clip)
    if sum(1 for r, v in ns.nrlog if r == 0x34) != 128 or ns.shown():
        fl.append('not every sprite hidden')
    if ns.nr.get(0x15, 0) & 1 != 1:
        fl.append('sprites not switched on')
    return fl


def _broken_at(patch, pattern, off, new):
    q = copy.copy(patch)
    h = bytearray(patch.hooks)
    a = patch.hooks.index(pattern)
    h[a + off:a + off + len(new)] = new
    q.hooks = bytes(h)
    return q


def _omit(patch, kind):
    q = copy.copy(patch)
    q.omit = set(patch.omit) | {kind}
    return q


def negative_patches(patch):
    """The broken builds, each from the patch's own tables and bytes: (name, patch)."""
    r_at = patch.hooks.index(bytes((0x3E, 123, 0xCD)), patch.syms['e_gdraw'] - CODE)
    out = [('sprites one pixel right', _broken_at(patch, b'\xC6\x20\x77\x3E\x00', 1, b'\x21')),
           ('sprites one row low', _broken_at(patch, b'\xCB\x3F\xC6\x20', 3, b'\x21')),
           ('palette block lost', _broken_at(patch, b'\xED\x23', 0, b'\x00\x00')),
           ('slot index off by one record', _broken_at(patch, b'\x1E\x10\xED\x30', 1, b'\x0F')),
           ('ink lost in the pattern upload', _broken_at(patch, b'\x3E\x10\xCB\x11', 1, b'\x00')),
           ('hidden sprite left on show', _broken_at(patch, b'\xED\x91\x38\x00', 3, b'\x80')),
           ('eviction guard dropped (a pattern in use this commit can be replaced)', _broken_at(patch, b'\xBE\x28', 1, b'\x00\x00')),
           ('flash bit taken for a colour', _broken_at(patch, b'\xE6\x7F\xD6\x44', 0, b'\x00\x00')),
           ('R off by one (guardian draw)', _broken_at(patch, bytes((0x3E, 123, 0xCD)), 1, b'\x7C') if r_at else None)]
    for nm, k in (('guardian draw site not applied', 'gdraw'), ('guardian erase site not applied', 'gerase'),
                  ('Willy erase site not applied', 'werase'), ('Willy draw site not applied', 'wdraw'),
                  ('commit site not applied', 'copier'), ('death-frame commit site not applied', 'copier2'),
                  ('game-over hide site not applied', 'over'), ('room-load hide site not applied', 'room'),
                  ('screen-clear hide site not applied', 'clear'), ('colour paint left in', 'paint')):
        out.append((nm, _omit(patch, k)))
    return out


# ---------------------------------------------------------------------------------------------------------------
# The whole run
# ---------------------------------------------------------------------------------------------------------------

def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : jet_set_willy_2 (guardians, arrows and Willy as sprites over the game\'s own XOR plots; colour paint skipped)')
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
        c, ex, states = verify(patch, r, stop=quick, collect=9)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        n_foot = c['visible colour cells checked (cells of the figure ink)']
        n_orig = c['cells of those the original painted']
        n_patched = c['attribute cells the patched code wrote']
        if not c['commit checks'] or not c['sprite pixels compared']:
            fails['no figure sprite compared: nothing verified'] = 1
        if not n_foot or not n_orig:
            fails['no figure-coloured cell seen in the original: the colour proof is empty'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        outcome = {}
        for nm, q in negs:
            caught = any(k.endswith('FAIL!') for k in unit_tests(q, states, per=3))
            if not caught:
                caught = any(k.endswith('!') for k in verify(q, r, stop=min(quick or 1500, 1500))[0])
            outcome[nm] = caught
        runchecks.negatives(runchecks.RUN, outcome)
        missed = [nm for nm, v in outcome.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        visiblecheck.report(runchecks.RUN, 'every sampled plot run from call to return on the original and the patched code from the same state; '
                            'screen colour cells holding the figure ink counted', n_foot, n_patched, n_orig)
        runchecks.measured(runchecks.RUN, 'hook events compared with the original code',
                           sum(c[k] for k in ('gdraw', 'gerase', 'werase', 'wdraw', 'copier', 'room', 'clear')),
                           sum(v for k, v in c.items() if k.endswith('!')))
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if k.endswith('cases')), len(negs) - len(missed), len(negs)))
        frames = max(c['frames'], 1)
        passes = max(c['copier'], 1)
        say('Visible   : method: every sampled plot (%d, the first 20 of a kind then every %dth) run from its call to its return on the original and the '
            'patched code from the same state; visible colour cells checked (cells holding ink of the figure) %d; cells still holding a figure colour '
            'in the build %d; cells of those the original painted %d (%d attribute cells written by its paint stores over the replay)' % (
                c['plots run from call to return, original and patched'], PAINT_STRIDE, n_foot, n_patched, n_orig,
                c['attribute cells stored by the colour paint']))
        reads = {k: v for k, v in c.items() if k.startswith('attribute reads of a figure-painted cell')}
        say('Attr reads: %s; of figure-painted cells: %s' % (
            ', '.join('%s %d' % (k[-4:], v) for k, v in sorted(c.items()) if k.startswith('attribute reads at ')) or 'none',
            ', '.join('%s %d' % (k[-4:], v) for k, v in sorted(reads.items())) or 'none'))
        kinds = ('gdraw', 'gerase', 'werase', 'wdraw', 'copier', 'room', 'clear')
        hk = {k: c['hook T %s' % k] / max(1, c[k]) for k in kinds}
        tt = c['hook T (3.5 MHz-equivalent, patched minus original)']
        say('Pace      : hooks minus the original code, 3.5 MHz-equivalent T (the commit runs at 28 MHz, counted an eighth): per call %s; per pass of the '
            'main loop %.0f T on %.0f T (%.2f frames a pass; the game is free-running, DI, no frame wait) = %.2f%% slower; worst frame %d T' % (
                ', '.join('%s %.0f' % (k, v) for k, v in hk.items()), tt / passes, 69888.0 * frames / passes, frames / passes,
                100.0 * tt / (69888.0 * frames), c['frame hook T max']))
        say('Blitter   : calls a frame (mean/most) %s; pattern bytes moved a commit %.0f on average, %d at most (%d uploads, one = 128 bytes by OUT after a '
            '1-bit to 4-bit conversion); worst frame %d upload bytes; the game\'s own copies stay: copier 4096 bytes LDIR a pass, room load 4096' % (
                ', '.join('%s %.2f/%d' % (k, c[k] / frames, c['most %s calls in a frame' % k]) for k in kinds),
                c['pattern bytes uploaded'] / passes, 128 * c['most pattern uploads in a commit'], c['most pattern uploads in a commit'],
                c['frame upload bytes max']))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d draws, %d erases, %d Willy draws, %d commits, %d shadow entries checked, '
            '%d sprite pixels, most sprites %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['gdraw'], c['gerase'] + c['werase'], c['wdraw'],
                c['copier'], c['shadow entries checked'], c['sprite pixels compared'], c['most sprites on show'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in sorted(c.items()):
            if not k.endswith('!') and k not in ('frames', 'segments') and not k.startswith('hook T') and not k.startswith('attribute reads'):
                say('            %s: %s' % (k, v))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
