"""Sir Lancelot (Melbourne House, 1984, 48K) - engine 'sir_lancelot': the moving figures as hardware sprites over the
game's own XOR pixels (overlay). Facts and decisions: games/sir_lancelot.md; hooks: asm/sir_lancelot_hooks.asm;
sites: docs/sites/sir_lancelot.json.

One mover (site local.mover.entry) draws every moving figure: Lancelot (record local.rec.player), the guards and
creatures (four records of 7 bytes from local.rec.guards) and the lives row (one call a life from the loop at
local.lives.call, the loop counter on the stack). It paints the figure's attribute cells, XORs the old and the new
16 x 16 image into the screen in one pass (plotter.entry) and commits the record. The hook after the pass
(local.mover.commit) shows the figure on a sprite over its pixels, in the colour the painter just used; the room
clear (screen.clear) hides every sprite. Every pixel and attribute write stays the game's: it reads figure pixels
(collisions) and painted cells (ladders, walls, figure against figure), so the painter is NOT skipped and no clash
is removed by the figure sprites alone.

Round 2 (attribute shadow, patch.attribute-shadow): the colour map the game's logic reads and its figure painter writes
moves to a hidden copy (the shadow, the visible map with bit 15 set). The one routine that builds every cell address
(local.attr.base) points the readers and the painter into the shadow; the scenery colour writers store to both maps;
so the visible map receives scenery colours only and the figure colours the painter writes never reach the screen.
Pixels are unchanged. The verify keeps the shadow model of the original's map (what every read sees) and the visible
map model (scenery only), and runs sampled propagation episodes of the real patched code beside the original.
"""
import collections
import os
import random

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, tailplace
from .detectors import is_sir_lancelot      # noqa: F401  (the registry's detector)

T = sitetable.load('sir_lancelot')
S = T.site
ROM_ORG = 0x386E                # not-address: the alt ROM image's free span starts here (the register block's home)
ALT_PAGE = 24
MOVER, COMMIT, CLEAR = S('local.mover.entry'), S('local.mover.commit'), S('screen.clear')
PLOT, PLOT_ROW = S('plotter.entry'), S('local.plotter.row')
PLAYER, LIVES, GUARDS = S('local.rec.player'), S('local.rec.lives'), S('local.rec.guards')
COLOUR_AT, LIVES_AT = S('local.var.colour'), S('local.var.lives')
SHADOW, NCELL, BUILDER = S('local.attr.shadow'), S('local.attr.count'), S('local.attr.builder')
ATTR0 = hwaddr.ATTR                     # the visible colour map; the shadow is the same map one bit up
PAINT_RD, PAINT_WR = S('local.attr.painter'), S('local.attr.paintwr')       # the painter's first read and its store
READERS = tuple(S('local.attr.reader%d' % i) for i in range(1, 12))        # the logic reads; with PAINT_RD: through the builder
TITLE = tuple(S('local.attr.title%d' % i) for i in (1, 2, 3))              # the title effect's own-pointer accesses
RD, RH, RAD, RAH, RSP, RPC, RT = 4, 6, 20, 22, 12, 24, 25                  # not-address: register indexes of the simulator
GUARD_STRIDE, GUARD_N, LIVES_ID, LIVES_MAX = 7, 4, 5, 10
NSPR = LIVES_ID + LIVES_MAX     # sprites 0 Lancelot, 1-4 guards, 5-14 the lives row
NEW_PHASE, OLD_PHASE = PLOT + 2, PLOT + 6       # the CALLs of the row plotter: the main registers (the new image), then the alternates (the old)
SITES = {   # addr: (original, opcode, hook symbol, resume, kind, length)
    COMMIT: ('fdcb0ac6', 0xC3, 'e_mv', 'ret', 'figure', 4),      # the hook runs the collision test and returns for it
    CLEAR: ('210040', 0xC3, 'e_cl', CLEAR + 3, 'clear', 3),
}


def _a(name):
    return S('local.attr.' + name)


ATTR = {    # addr: (original, hook symbol, resume ('ret' = the return address on the stack, 'ret2' = under one pushed word),
            #        kind, length, DE holds a shadow cell on entry, DE still does on exit)
    _a('base'): ('f65857', 'e_base', 'ret', 'cell address', 3, False, True),
    _a('wipe'): ('771910fc', 'e_wipe', _a('wipe') + 4, 'wipe', 4, False, False),
    _a('feature'): ('772c771910fa', 'e_feat', _a('feature') + 6, 'feature', 6, False, False),
    _a('clear'): ('01ff023607edb0c9', 'e_clr', 'ret', 'map clear', 8, False, False),
    _a('marker'): ('121c12c9', 'e_mark', 'ret', 'marker', 4, True, True),
    _a('cycle'): ('12fdcb0a4e', 'e_cyc', _a('cycle') + 5, 'colour cycle', 5, True, True),
    _a('tile'): ('12d1c9', 'e_tile', 'ret2', 'tile', 3, True, False),
    _a('blast'): ('121312', 'e_blast', _a('blast') + 3, 'blast', 3, True, True),
}
HK = {a: dict(orig=bytes.fromhex(o), sym=sy, resume=r, kind=k, n=n, din=False, dout=False)
      for a, (o, _op, sy, r, k, n) in SITES.items()}
HK.update({a: dict(orig=bytes.fromhex(o), sym=sy, resume=r, kind=k, n=n, din=di, dout=do)
           for a, (o, sy, r, k, n, di, do) in ATTR.items()})
INTERIORS = tuple(a + k for a, h in HK.items() for k in range(1, h['n']))
PIX_CLEAR = _a('clear') - 2             # the pixel clear's LDIR: its last byte lands on cell 0 of the visible map (7 follows at once)
# the store instructions of the scenery writers the original runs (their PCs): the hooks above do their work
WRITERS = {_a('wipe'), _a('feature'), _a('feature') + 2, _a('clear') + 3, _a('clear') + 5, _a('marker'), _a('marker') + 2,
           _a('cycle'), _a('tile'), _a('blast'), _a('blast') + 2}
CLEAR_LDIR = _a('clear') + 5            # the map fill reads the cell it just wrote
CMP = list(range(0, 13)) + [14] + list(range(16, 25)) + [26, 27]   # all registers but R, T, MEMPTR
DEAD = 24                       # not-address: stack bytes below SP a hook may leave different (its own calls and pushes)
_HERE = os.path.dirname(os.path.abspath(__file__))
COLOUR_NAMES = {'Lancelot': 'the game\'s own white', 'guards': 'their own colours (2 red, 6 yellow)', 'lives': 'yellow'}


def load_profile():
    return enginekit.load_profile('sir_lancelot')


class Patch:
    name = 'Sir Lancelot figures -> hardware sprites over the XOR figures (altrom, stateless, painter kept)'
    uses_printer_buffer = True          # the game's stack and data live in the printer buffer
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, prof=None, rom_code=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, h['orig'], (b'\xC3' + self.syms[h['sym']].to_bytes(2, 'little')).ljust(h['n'], b'\0'))
                      for a, h in HK.items()]
        self.extra_banks = {}

    def apply(self, snap):
        if not is_sir_lancelot(snap):
            raise ValueError('Not the supported Sir Lancelot snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - hwaddr.BANK_SIZE:a - hwaddr.BANK_SIZE + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %d (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - hwaddr.BANK_SIZE:a - hwaddr.BANK_SIZE + len(new)] = new
        n = hwaddr.BANK_SIZE
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.tail_addr = tailplace.FALLBACK      # the game reads 0x5BB5 and more before writing: the tail's place is
        enginekit.restore_tail(self, snap)       # temporary, its bytes are put back before the game starts
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}


# ---------------------------------------------------------------------------------------------
# Next-side state
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self):
        self.nr = {}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.patp = 0
        self.ports = []
        self.sel = 0                    # NextReg select (port 0x243B)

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
        return bool(self.attr[i][3] & 0x80)

    def pixels(self, i, out=None):
        """Ink pixels of a visible 4-bit sprite in ULA coordinates, inside the screen."""
        out = set() if out is None else out
        a0, a1, a2, a3, a4 = self.attr[i]
        if not a3 & 0x80:
            return out
        if not (a3 & 0x40 and a4 & 0x80):
            out.add('not a 4-bit sprite')
            return out
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            p = base + j * 8
            for k in range(8):
                b = self.pat[p + k]
                if b:
                    if b >> 4 and 0 <= y + j < 192:
                        out.add((x + 2 * k, y + j))
                    if b & 15 and 0 <= y + j < 192:
                        out.add((x + 2 * k + 1, y + j))
        return out


def screen_xy(a):
    return ((a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38))


def layer_pixels(layer):
    out = set()
    for a, m in layer.items():
        x, y = screen_xy(a)
        for k in range(8):
            if m >> (7 - k) & 1:
                out.add((x + k, y))
    return out


def figure_key(get, ix, sp):
    """The sprite a mover call belongs to, from the record IX and (the lives row) the loop counter on the stack at
    SP+5; None for a record that is not a figure. The game's own layout, read independently of the hook."""
    if ix == PLAYER:
        return 0
    if ix == LIVES:
        n = min(get(LIVES_AT), LIVES_MAX)
        k = n - get(sp + 5)
        return LIVES_ID + k if 0 <= k < LIVES_MAX else None
    d = ix - GUARDS
    if 0 <= d < GUARD_STRIDE * GUARD_N and d % GUARD_STRIDE == 0:
        return 1 + d // GUARD_STRIDE
    return None


# ---------------------------------------------------------------------------------------------
# One event: original and patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov. log: also the (cell, value, writer PC) of every colour map write."""

    def __init__(self, get, log=False):
        self.get = get
        self.ov = {}
        self.sim = None
        self.wlog = [] if log else None

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.BANK_SIZE:
            self.ov[a] = v
            if self.wlog is not None and ATTR0 <= a < ATTR0 + NCELL:
                self.wlog.append((a - ATTR0, v, self.sim.registers[RPC]))

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: alt ROM below 0x4000, site bytes patched, the shadow map from sm (the model's bytes)."""

    def __init__(self, get, alt, psite, sm=None):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.romw = alt, psite, 0
        self.sm = sm if sm is not None else bytearray(NCELL)

    def __getitem__(self, a):
        if a < hwaddr.BANK_SIZE:
            return self.alt[a]
        v = self.psite.get(a)
        if v is not None:
            return v
        if SHADOW <= a < SHADOW + NCELL:
            v = self.ov.get(a)
            return self.sm[a - SHADOW] if v is None else v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < hwaddr.BANK_SIZE:
            self.romw += 1
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:   # NR 7 reads back the programmed speed in bits 1:0
            return self.ns.nr.get(getattr(self.ns, 'sel', 0), 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _run(sim, stop, limit=300000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:hwaddr.BANK_SIZE] = patch.page
    return alt


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _stop(hk, get, R):
    """The address both machines run to: a fixed resume point, or the return address on the stack."""
    r = hk['resume']
    if r in ('ret', 'ret2'):
        sp = R[RSP] + (2 if r == 'ret2' else 0)
        return get(sp) | get(sp + 1) << 8
    return r


def event(patch, pc, get, R, ns, alt, psite, sm=None):
    """-> (failures, hook T, stack depth the hook used below SP, (visible map writes, shadow writes) as {cell: value}).
    Both machines run from the same state to the same resume point. A colour map hook runs the patched machine with the
    shadow in the pointer it was entered with (bit 7 of D); its writes must be the original's, to the visible map and
    (shifted up) to the shadow."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    hk = HK[pc]
    stop = _stop(hk, get, R)
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    p = _OvP(get, alt, psite, sm)
    Rp = list(R)
    if hk['din']:
        Rp[RD] |= 0x80
    sp = machine(Sim, p, Rp, 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    speed = ns.nr.get(hwaddr.NR_TURBO, 0)
    try:
        reached = _run(sp, stop)
    except Exception as x:                     # a broken hook running away (a negative control)
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, 0, 0, ({}, {})
    if not reached:
        fl.append('hook did not reach the resume point')
        return fl, 0, 0, ({}, {})
    for i in CMP:
        a, b = so.registers[i], sp.registers[i]
        if i == RD and hk['dout']:
            if b != a | 0x80:
                fl.append('register D: original %02X, patched %02X (expected bit 7 set)' % (a, b))
        elif a != b:
            fl.append('register %d: original %02X, patched %02X' % (i, a, b))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr.get(hwaddr.NR_TURBO, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(hwaddr.NR_TURBO, 0)))
    if ports != ns.ports[n0:]:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[n0:][:3]))
    del ns.ports[n0:]
    vo = {a - ATTR0: v for a, v in o.ov.items() if ATTR0 <= a < ATTR0 + NCELL}
    vp = {a - ATTR0: v for a, v in p.ov.items() if ATTR0 <= a < ATTR0 + NCELL}
    sh = {a - SHADOW: v for a, v in p.ov.items() if SHADOW <= a < SHADOW + NCELL}
    if vp != vo:
        fl.append('visible map writes differ: original %s, patched %s' % (sorted(vo.items())[:2], sorted(vp.items())[:2]))
    if sh != vo:
        fl.append('shadow writes differ from the original map writes: original %s, shadow %s' % (sorted(vo.items())[:2], sorted(sh.items())[:2]))
    top = sp.registers[12]
    depth = 0
    for a in set(o.ov) | set(p.ov):
        if ATTR0 <= a < ATTR0 + NCELL or SHADOW <= a < SHADOW + NCELL:
            continue
        vo_ = o.ov.get(a, get(a))
        vp_ = p.ov.get(a, get(a))
        if top - 64 <= a < top and a in p.ov and (a not in o.ov or hk['kind'] == 'figure' and vo_ != vp_):    # below the live SP: the hook's own stack (a figure hook also runs the collision test's CALLs there)
            depth = max(depth, top - a)
            if top - a > DEAD:
                fl.append('stack used %d bytes below SP' % (top - a))
            continue
        if vo_ != vp_:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo_, vp_))
            break
    return fl, sp.registers[25] - so.registers[25], depth, (vp, sh)


def _levels(sim, target, want, st, limit):
    """Run until `want` returns beyond the SP `target` have happened (a RET that leaves SP above it), the instruction
    limit, or an instruction that reads R (the game's random numbers differ by design). -> None or the reason."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    while st['rets'] < want:
        pc = R[RPC]
        op = mem[pc]
        if op == 0xED and mem[pc + 1] == 0x5F:
            return 'reads R'
        sp = R[RSP]
        ops[op]()
        st['n'] += 1
        if st['n'] > limit:
            return 'limit'
        if (op == 0xC9 or op & 0xC7 == 0xC0) and R[RSP] == sp + 2 and R[RSP] > target:
            st['rets'] += 1
    return None


def episode(patch, get, R, alt, psite, sm, ns, limit=20000, levels=8):  # not-address: instruction and return-level caps
    """Propagation check: from a call of the cell address builder, the original and the PATCHED game run on from the same
    state until the routine that called it (and then its caller, up to `levels` returns) has returned. Whatever the
    patched code does with a shadow pointer (the readers' compares, the painter, the scenery writers) must leave the
    registers as the original's (bit 7 of D/H may stay set while the cell pointer lives) and write the original's cells
    to the visible map (scenery writes) and to the shadow (every write). -> (failures, level converged at or 0, note)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    o = _Ov(get, log=True)
    so = machine(Sim, o, list(R), 'o')
    o.sim = so
    so.set_tracer(_Ports(ports=[]))
    p = _OvP(get, alt, psite, sm)
    p.wlog = []
    sp = machine(Sim, p, list(R), 'p')
    p.sim = sp
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    target = R[RSP] + 2
    so_st, sp_st = {'n': 0, 'rets': 0}, {'n': 0, 'rets': 0}
    fl = []
    done = 0
    note = ''
    for lv in range(1, levels + 1):
        try:
            ro, rp = _levels(so, target, lv, so_st, limit), _levels(sp, target, lv, sp_st, limit)
        except Exception as x:
            fl.append('patched code crashed: %s' % str(x)[:80])
            break
        if ro or rp:
            note = ro or rp
            if ro != rp:
                fl.append('one machine stopped (%s / %s)' % (ro, rp))
            break
        if so.registers[RPC] != sp.registers[RPC]:
            fl.append('level %d: original at %04X, patched at %04X' % (lv, so.registers[RPC], sp.registers[RPC]))
            break
        delta = False
        for i in CMP:
            a, b = so.registers[i], sp.registers[i]
            if a == b:
                continue
            if (i in (RD, RH, RAD, RAH, 0, 16) and b == a | 0x80) or (i in (1, 17) and (a ^ b) & ~0x84 == 0):
                delta = True                    # a cell pointer's bit 7, or what OR H / LD A,H made of it (A, and the S and P/V flags)
                continue
            fl.append('level %d register %d: original %02X, patched %02X' % (lv, i, a, b))
        if fl:
            break
        if not delta:
            done = lv
            break
        note = 'bit 7 of a cell pointer register still set after %d return(s)' % lv
    del ns.ports[n0:]
    last = {}
    allw = {}
    for cell, v, wpc in o.wlog:
        allw[cell] = v
        if wpc != PAINT_WR:
            last[cell] = v
    vp = {a - ATTR0: v for a, v in p.ov.items() if ATTR0 <= a < ATTR0 + NCELL}
    sh = {a - SHADOW: v for a, v in p.ov.items() if SHADOW <= a < SHADOW + NCELL}
    if not fl and not (so_st['n'] > limit or sp_st['n'] > limit) and note != 'reads R':
        if vp != last:
            fl.append('episode: visible map writes differ (scenery only expected): original %s, patched %s' % (sorted(last.items())[:2], sorted(vp.items())[:2]))
        if sh != allw:
            fl.append('episode: shadow writes differ from the original map writes: original %s, shadow %s' % (sorted(allw.items())[:2], sorted(sh.items())[:2]))
        top = min(so.registers[RSP], sp.registers[RSP])
        for a in set(o.ov) | set(p.ov):
            if ATTR0 <= a < ATTR0 + NCELL or SHADOW <= a < SHADOW + NCELL or a < top:
                continue
            if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
                fl.append('episode: memory %04X: original %02X, patched %02X' % (a, o.ov.get(a, get(a)), p.ov.get(a, get(a))))
                break
    return fl, done, note, so_st['n'] + sp_st['n']


def run_setup(patch, get, R):
    """The start-up stub on its own: -> (shadow bytes it leaves, failures). It runs once before the game; the shadow is
    to start as the visible map."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    base = Patch.setup_call
    sp0 = SHADOW + 4 * NCELL                  # a scratch stack and a stop address above the shadow
    stop = sp0 + 0x100
    o = _Ov(get)
    for i, b in enumerate(patch.stub_extra):
        o.ov[base + i] = b
    pre = set(o.ov)
    o.ov[sp0], o.ov[sp0 + 1] = stop & 255, stop >> 8
    regs = list(R)
    regs[RSP], regs[RPC] = sp0, base
    sim = machine(Sim, o, regs, 'o')
    ns = NextState()
    install(sim, ns.nextreg)
    sim.set_tracer(_Ports(ns=ns))
    fl = []
    if not _run(sim, stop):
        fl.append('start-up stub did not return')
    out = bytearray(o.ov.get(SHADOW + i, get(SHADOW + i)) for i in range(NCELL))
    for a in set(o.ov) - pre - {sp0, sp0 + 1}:
        if not SHADOW <= a < SHADOW + NCELL:
            fl.append('start-up stub wrote %04X outside the shadow' % a)
            break
    return out, fl


class _Models:
    """The converted game's two colour maps beside the original's (the live memory, A): S the shadow (the hooks' own
    writes), M the visible map (scenery only), SC what the scenery writers alone left (from the original's writes
    by PC, independent of the hooks)."""

    def __init__(m, a):
        m.S, m.M, m.SC = bytearray(a), bytearray(a), bytearray(a)
        m.synced = True                  # S == A


def verify(patch, rzx_path, stop=None, every=16, progress=None, collect=0, neg=(), episodes=True):
    """Replay the RZX on the original (each segment from its own snapshot); an event at every site; the sprite of
    the figure against the pixels its mover call XORed in; the colour maps: every read sees the shadow's value, the
    shadow equals the original's map, the visible map holds scenery colours only; propagation episodes of the patched
    code beside the original. neg: model faults for the negative controls ('painter_v': the painter's store lands in
    the visible map, 'reader_v': the readers read the visible map). -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    SITE = {a for a, old, new in patch.sites}
    INTER = set(INTERIORS)
    lo, hi = PLOT_ROW, PLOT_ROW + 16
    readers = set(READERS) | {PAINT_RD}
    memo = {}
    seen = collections.Counter()

    class H:
        read_filter = (0, set(range(ATTR0, ATTR0 + NCELL)) | set(range(SHADOW, SHADOW + NCELL)))

        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.prev = 0
            h.mod = None
            h.reset()

        def reset(h):
            h.ns = NextState()
            h.cur = None                    # the figure the mover in progress draws
            h.phase = None
            h.new = {}                      # screen address -> the new image's byte, this call
            h.truth = {}                    # key -> pixels of its last call
            h.drawn = set()
            h.pcells = []                   # the cells the painter wrote for the mover call in progress
            h.pending = None                # (resume PC, visible writes, shadow writes) of the colour hook in flight

        def amap(h):
            m = h.mem
            if hasattr(m, 'm'):
                return bytes(m.m[ATTR0:ATTR0 + NCELL])
            return bytes(m[ATTR0 + i] for i in range(NCELL))

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            h.reset()
            c['segments'] += 1
            a = h.amap()
            h.mod = _Models(a)
            S, bad = run_setup(patch, h.get, h.R)
            for k in bad:
                h.fail('start-up: ' + k)
            h.mod.S = S
            h.mod.synced = bytes(S) == a
            if not h.mod.synced:
                h.fail('start-up stub: the shadow is not a copy of the visible map')

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress and n % 1000 == 0:
                progress(n, c)
            if h.mod is None:
                return
            m, a = h.mod, h.amap()
            if h.pending:
                c['frames ended inside a colour hook (maps not compared)'] += 1
                return
            diff = sum(1 for x, y in zip(a, m.SC) if x != y) if a != bytes(m.SC) else 0
            if diff:
                c['frames the original map differs from the scenery-only map'] += 1
                c['cells (all frames) the original map differs from the scenery-only map'] += diff
            bad = sum(1 for x, y in zip(m.M, m.SC) if x != y) if m.M != m.SC else 0
            if bad:
                h.fail('visible map holds a colour no scenery writer stored', (bad,))
                c['visible cells differing from scenery-only'] += bad
            c['frames checked: visible map == scenery-only'] += 1
            if m.synced:
                c['frames checked: shadow == original map'] += 1
                if bytes(m.S) != a:
                    h.fail('shadow differs from the original map', (sum(1 for x, y in zip(m.S, a) if x != y),))
            else:
                c['frames not compared (title effect wrote the visible map since the last clear)'] += 1

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def get(h, a):
            m = h.mem
            return m.m[a] if hasattr(m, 'm') else m[a]

        def on_read(h, a, pc, mem):
            if SHADOW <= a < SHADOW + NCELL:
                h.fail('the game read the shadow area', (a, pc))
                return
            m = h.mod
            i = a - ATTR0
            if pc in readers:
                c['colour reads by the logic and the painter'] += 1
                got = m.M[i] if 'reader_v' in neg else m.S[i]
                if not m.synced:
                    h.fail('a logic read while the shadow was stale', (pc, a))
                elif got != h.get(a):
                    h.fail('a logic read sees another colour than the original', (pc, a, got, h.get(a)))
            elif pc in TITLE:
                c['colour reads by the title effect'] += 1
                if m.M[i] != h.get(a):
                    h.fail('title read sees a different visible map', (pc, a))
            elif pc != CLEAR_LDIR:
                h.fail('colour read from an unlisted PC', (pc, a))

        def on_write(h, a, v, pc, mem):
            if a in psite:
                h.fail('game wrote a patch site', (a,))
            if SHADOW <= a < SHADOW + NCELL:
                h.fail('the game wrote the shadow area', (a, pc))
            if ATTR0 <= a < ATTR0 + NCELL:
                m, i = h.mod, a - ATTR0
                c['colour writes'] += 1
                if pc == PAINT_WR:
                    c['painter stores'] += 1
                    if 'painter_v' in neg:
                        m.M[i] = v
                    else:
                        m.S[i] = v
                    if h.cur is not None:
                        h.pcells.append(i)
                else:
                    m.SC[i] = v
                    if pc in TITLE or pc == PIX_CLEAR:
                        m.M[i] = v              # the title effect and the pixel clear store to the visible map only
                        m.synced = False
                    elif pc not in WRITERS:
                        h.fail('colour write from an unlisted PC', (pc, a))
            if h.cur is not None and h.phase == 'new' and lo <= pc < hi and hwaddr.SCREEN <= a <= hwaddr.SCREEN_END:
                d = h.get(a) ^ v                # the plotter XORs the image byte into the screen
                if d:
                    h.new[a] = h.new.get(a, 0) | d

        def attr_event(h, pc):
            hk = HK[pc]
            if h.pending is not None:
                if h.pending[3] != pc:
                    h.fail('a colour hook site reached inside another colour hook', (pc,))
                c['loop iterations of a colour hook (the first entry covered them)'] += 1
                return
            key = ('base', h.R[0]) if hk['kind'] == 'cell address' else None
            if key and key in memo:
                fl, t = memo[key]
                wr = ({}, {})
            else:
                fl, t, _d, wr = event(patch, pc, h.get, h.R, h.ns, alt, psite, h.mod.S)
                if key:
                    memo[key] = (fl, t)
            c['colour hook events (%s)' % hk['kind']] += 1
            c['colour hook T (game speed, patched minus original)'] += t
            for k in fl:
                h.fail('%s: %s' % (hk['kind'], k))
            vp, sh = wr
            if vp or sh:
                h.pending = (_stop(hk, h.get, h.R), vp, sh, pc)     # the models take the writes when the original has made them
            if hk['kind'] == 'map clear':
                h.mod.synced = True

        def before(h, pc):
            prev, h.prev = h.prev, pc
            if h.pending and pc == h.pending[0]:
                _r, vp, sh, _s = h.pending
                for i, v in vp.items():
                    h.mod.M[i] = v
                for i, v in sh.items():
                    h.mod.S[i] = v
                h.pending = None
            if pc == BUILDER:
                c['builder calls'] += 1
                if episodes and h.mod.synced:
                    ret = h.get(h.R[RSP]) | h.get(h.R[RSP] + 1) << 8
                    seen[ret] += 1
                    if seen[ret] <= 12 or seen[ret] % 61 == 0:
                        fl, lv, note, n = episode(patch, h.get, h.R, alt, psite, h.mod.S, NextState())
                        c['propagation episodes'] += 1
                        c['episode instructions (both machines)'] += n
                        c['episodes ended: registers equal at return %d' % lv if lv else 'episodes ended: %s' % (note or 'registers equal with bit 7 of a cell pointer')] += 1
                        if not lv and not fl:
                            c['  unresolved, builder called from %04X: %s' % (ret, note[:20])] += 1
                        for k in fl:
                            h.fail(k, (ret,))
            if pc == MOVER:
                h.cur = figure_key(h.get, h.R[8] << 8 | h.R[9], h.R[12])
                h.phase, h.new = None, {}
                h.pcells = []
                c['mover calls'] += 1
                if h.cur is None:
                    h.fail('mover call for no known figure', (h.R[8] << 8 | h.R[9],))
            elif pc == OLD_PHASE:
                h.phase = 'old'
            elif pc == NEW_PHASE:
                h.phase = 'new'
            if pc in SITE:
                kind = HK[pc]['kind']
                if kind not in ('figure', 'clear'):
                    h.attr_event(pc)
                    cnt[pc] += 1
                    return
                c[kind] += 1
                cnt[pc] += 1
                if pc == COMMIT and h.cur is None:
                    return
                if pc == COMMIT and collect and len(states) < collect and c['figure'] % 41 == 1:
                    states.append((pc, list(h.R), bytes(h.get(a) for a in range(65536))))
                if pc == CLEAR:
                    h.truth.clear()
                    h.drawn.clear()
                    if collect and len(states) < collect + 2:
                        states.append((pc, list(h.R), bytes(h.get(a) for a in range(65536))))
                fl, t, depth, _w = event(patch, pc, h.get, h.R, h.ns, alt, psite, h.mod.S)
                c['hook T (28 MHz, patched minus original)'] += t
                c['most stack below SP'] = max(c['most stack below SP'], depth)
                for k in fl:
                    h.fail('%s: %s' % (kind, k))
                if pc == COMMIT:
                    h.phase = None
                    key = h.cur
                    h.drawn.add(key)
                    h.truth[key] = layer_pixels(h.new)
                    got = h.ns.pixels(key)
                    if h.truth[key] != got:
                        h.fail('figure %d != sprite' % key, (sorted(h.truth[key] - got)[:3], sorted(got - h.truth[key], key=str)[:3]))
                    else:
                        c['sprite pixels compared'] += len(got)
                    c['figure checks'] += 1
                    h.under(key)
                    if c['figure'] % every == 0:
                        h.all()
                else:
                    h.all()
            elif pc in INTER:
                cnt[pc] += 1
                if prev not in h.site_range.get(pc, ()):
                    h.fail('the game jumped into a patched site', (pc, prev))

        def under(h, key):
            """The cells under the figure just drawn: the visible map holds the scenery colour, the original's map the
            figure's."""
            m = h.mod
            a = h.amap()
            n = len(h.pcells)
            c['cells under figures'] += n
            c['cells under figures where the original map shows a figure colour'] += sum(1 for i in h.pcells if a[i] != m.SC[i])
            bad = sum(1 for i in h.pcells if m.M[i] != m.SC[i])
            c['visible cells under figures holding a figure colour'] += bad
            if bad:
                h.fail('visible cells under figure %d hold a figure colour' % key, (bad,))

        def all(h):
            c['sprite set checks'] += 1
            for i in range(128):
                if i in h.drawn:
                    if h.ns.pixels(i) != h.truth[i]:
                        h.fail('sprite %d changed since its figure was drawn' % i)
                elif h.ns.visible(i):
                    h.fail('sprite %d shown for no figure' % i)

    cnt = collections.Counter()
    states = []
    h = H()
    h.site_range = {a + k: range(a, a + hk['n']) for a, hk in HK.items() for k in range(1, hk['n'])}
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    return (c, dict(ex), states) if collect else (c, dict(ex))


def expected_sprite(get, key, x_col, rowpix, image):
    """What the figure hook leaves in sprite key: (attributes, 128 pattern bytes). Independent of the hook code."""
    col = get(COLOUR_AT)
    pal = (col & 7) | (8 if col & 0x40 else 0)
    pat = bytearray()
    for r in range(16):
        for cc in range(2):
            v = get(image + 2 * r + cc)
            pat += bytes((0x10 if v & (0x80 >> 2 * k) else 0) | (1 if v & (0x40 >> 2 * k) else 0) for k in range(4))
    x = x_col * 8
    return [(x + 32) & 255, rowpix + 32, pal << 4 | (x + 32) >> 8, 0xC0 | key, 0x80], bytes(pat)


def unit_tests(patch, states):
    """Every figure kind, colour and edge position at the mover hook, from states the recordings reached: registers
    and memory as the original's (event), the sprite as expected_sprite; the clear hook with every sprite shown."""
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    figs = [PLAYER, GUARDS, GUARDS + GUARD_STRIDE, GUARDS + 2 * GUARD_STRIDE, GUARDS + 3 * GUARD_STRIDE]
    figs += [GUARDS + 4 * GUARD_STRIDE, GUARDS - 1, LIVES + 1]            # past the table: no sprite
    for pc, R, mem in [x for x in states if x[0] == COMMIT][:4]:
        sp = R[12]
        for ix in figs + [LIVES] * 12:
            for colour in (0x07, 0x46, 0x02, 0x00):
                for n, (col, row) in enumerate(((0, 0), (31, 191), (13, 100), (5, 7))):
                    m = bytearray(mem)
                    R2 = list(R)
                    R2[8], R2[9] = ix >> 8, ix & 255
                    m[COLOUR_AT] = colour
                    live = ix == LIVES
                    if live:
                        m[LIVES_AT] = 3 + n * 3                 # 3, 6, 9, 12 lives: the row shows at most ten
                        m[sp + 5] = 1 + (len(c) + n) % (m[LIVES_AT] if m[LIVES_AT] < LIVES_MAX else LIVES_MAX)
                    de = hwaddr.SCREEN | (row & 0xC0) << 5 | (row & 7) << 8 | (row & 0x38) << 2 | col
                    R2[4], R2[5] = de >> 8, de & 255
                    ns = NextState()
                    ns.nr[hwaddr.NR_TURBO] = (col + row + n) % 4         # entered at each CPU speed in turn
                    for k in range(NSPR):
                        ns.attr[k] = [9, 9, 0, 0xC0 | k, 0x80]       # shown before: a hidden result must hide it
                    fl, _, _, _ = event(patch, pc, m.__getitem__, R2, ns, alt, psite)
                    image = R2[6] << 8 | R2[7]
                    key = figure_key(m.__getitem__, ix, sp)
                    bad = list(fl)
                    if key is None:
                        if any(ns.attr[k] != [9, 9, 0, 0xC0 | k, 0x80] for k in range(NSPR)):
                            bad.append('sprite changed for a record that is not a figure')
                    else:
                        want = expected_sprite(m.__getitem__, key, col, row, image)
                        if ns.attr[key] != want[0] or bytes(ns.pat[key * 256:key * 256 + 128]) != want[1]:
                            bad.append('sprite %s, expected %s' % (ns.attr[key], want[0]))
                        if any(ns.attr[k] != [9, 9, 0, 0xC0 | k, 0x80] for k in range(NSPR) if k != key):
                            bad.append('another sprite changed')
                    k = 'figure hook %s' % ('past the table' if key is None else 'lives row' if live else 'sprite')
                    c[k + (' FAIL!' if bad else ' ok')] += 1
                    if bad and c['  example'] < 3:
                        c['  example'] += 1
                        c['  %s ix=%04X colour=%02X: %s' % (k, ix, colour, bad[:2])] += 1
    for pc, R, mem in [x for x in states if x[0] == CLEAR][:4]:
        for n in range(4):
            ns = NextState()
            ns.nr[hwaddr.NR_TURBO] = n
            for k in range(NSPR):
                ns.attr[k] = [9, 9, 0, 0xC0 | k, 0x80]
            fl, _, _, _ = event(patch, pc, mem.__getitem__, list(R), ns, alt, psite)
            bad = list(fl) + ['sprite %d left shown' % k for k in range(NSPR) if ns.visible(k)]
            c['clear hook' + (' FAIL!' if bad else ' ok')] += 1
            if bad and c['  example'] < 3:
                c['  example'] += 1
                c['  clear hook: %s' % bad[:2]] += 1
    return c


def attr_units(patch, states):
    """Every colour map hook from states the recording reached, with the maps random and different (shadow != visible):
    registers, memory and the writes to both maps as the original's (event). The cell address hook for every value it
    can see; the pointer hooks for every cell of the map; the loops for every start cell, step and count; the clear
    from the map's start. Includes the death flash, which the recording never reaches."""
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    rnd = random.Random(2026)
    base = [x for x in states if x[0] == COMMIT][:1]
    if not base:
        return c
    pc0, R0, mem0 = base[0]
    sp = R0[RSP]

    def run(pc, regs, tag, mem=None):
        m = bytearray(mem0 if mem is None else mem)
        for i in range(NCELL):
            m[ATTR0 + i] = rnd.randrange(256)
        sm = bytearray(rnd.randrange(256) for _ in range(NCELL))
        ret = hwaddr.SCREEN + 0x2000 + rnd.randrange(0x400)              # a return address, never run
        m[sp], m[sp + 1] = ret & 255, ret >> 8
        m[sp + 2], m[sp + 3] = ret & 255, ret >> 8
        R = list(R0)
        R[RPC] = pc
        for k, v in regs.items():
            R[k] = v
        ns = NextState()
        ns.nr[hwaddr.NR_TURBO] = rnd.randrange(4)
        fl, _t, _d, _w = event(patch, pc, m.__getitem__, R, ns, alt, psite, sm)
        c['attr hook %s %s' % (HK[pc]['kind'], 'FAIL!' if fl else 'ok')] += 1
        if fl and c['  example'] < 4:
            c['  example'] += 1
            c['  %s: %s %s' % (tag, fl[:2], {k: hex(v) for k, v in regs.items()})] += 1

    c['shadow is the visible map one bit up, whole map inside it %s' % ('ok' if SHADOW ^ ATTR0 == 1 << 15 and (SHADOW + NCELL - 1) >> 8 == (SHADOW >> 8) + 2 else 'FAIL!')] += 1
    for a_ in range(256):
        for dd in (0x00, 0x58, 0xFF):
            run(_a('base'), {0: a_ & 3, 1: rnd.randrange(256), RD: dd}, 'builder')
    for cell in range(NCELL):
        d, e = (ATTR0 + cell) >> 8, (ATTR0 + cell) & 255
        for kind in ('marker', 'cycle', 'tile', 'blast'):
            if kind == 'blast' and cell == NCELL - 1:
                continue                        # the death flash stores two neighbouring cells: never the last
            run(_a(kind), {0: rnd.randrange(256), RD: d, 5: e}, kind)
    for cell in range(0, NCELL, 3):
        for step, cnt in ((0x20, 16), (-0x20, 16), (0x20, 1), (0x20, 5)):
            top = ATTR0 + cell
            last = top + step * (cnt - 1)
            if ATTR0 <= last < ATTR0 + NCELL:
                for kind, a_ in (('wipe', 0), ('feature', 0x46)):
                    drift = 1 if kind == 'feature' else 0           # the feature's second cell steps right once per row
                    path, x = [], top
                    for _k in range(cnt):           # the loop as the game runs it (INC L wraps inside its page)
                        path.append(x)
                        if drift:
                            x = x & ~255 | (x + 1) & 255
                            path.append(x)
                        x = (x + step) & 0xFFFF
                    if not all(ATTR0 <= x < ATTR0 + NCELL for x in path):
                        continue                # a case the game never builds: cells outside the map
                    run(_a(kind), {0: a_, 2: cnt, RH: top >> 8, 7: top & 255, RD: step >> 8 & 255, 5: step & 255}, kind)
    for _ in range(8):
        run(_a('clear'), {RH: ATTR0 >> 8, 7: ATTR0 & 255, RD: (ATTR0 + 1) >> 8, 5: (ATTR0 + 1) & 255}, 'map clear')
    # the start-up stub: shadow := visible map, nothing else written
    for _ in range(4):
        m = bytearray(mem0)
        for i in range(NCELL):
            m[ATTR0 + i] = rnd.randrange(256)
        out, fl = run_setup(patch, m.__getitem__, R0)
        bad = list(fl) + (['shadow differs from the visible map'] if bytes(out) != bytes(m[ATTR0:ATTR0 + NCELL]) else [])
        c['start-up copy %s' % ('FAIL!' if bad else 'ok')] += 1
        if bad and c['  example'] < 4:
            c['  example'] += 1
            c['  start-up: %s' % bad[:2]] += 1
    return c


def _broken(patch, sym, new):
    import copy
    q = copy.copy(patch)
    a = patch.syms[sym] - 0x2000
    page = bytearray(patch.page)
    page[a:a + len(new)] = new
    q.page = bytes(page)
    return q


def _edit(patch, sym, off, n):
    """A copy whose hook code has n bytes at sym + off replaced by NOPs."""
    import copy
    q = copy.copy(patch)
    a = patch.syms[sym] - 0x2000 + off
    page = bytearray(patch.page)
    page[a:a + n] = bytes(n)
    q.page = bytes(page)
    return q


def _no_copy(patch):
    """A copy whose start-up stub no longer copies the visible map to the shadow."""
    import copy
    q = copy.copy(patch)
    a = patch.syms['neg_s'] - Patch.setup_call
    stub = bytearray(patch.stub_extra)
    stub[a:a + 11] = bytes(11)
    q.stub_extra = bytes(stub)
    return q


def negative_patches(patch):
    """-> [(name, patched build, model faults for verify)]: each must make a check fail."""
    import copy
    no_site = copy.copy(patch)
    no_site.sites = [s for s in patch.sites if s[0] != COMMIT]
    no_base = copy.copy(patch)
    no_base.sites = [s for s in patch.sites if s[0] != _a('base')]
    figs = [('figure hook leaves the CPU at 28 MHz', _broken(patch, 'neg_spd', b'\0\0\0'), ()),
            ('sprites one row low', _broken(patch, 'neg_y', b'\xC6\x21'), ()),
            ('ink lost in the pattern upload', _broken(patch, 'neg_pix', b'\xAF'), ()),
            ('figure hook never shows the sprite', _broken(patch, 'neg_skip', b'\0\0\0'), ()),
            ('lives row figures share a sprite', _broken(patch, 'neg_life', b'\x90\x90'), ()),
            ('room clear leaves the sprites', _broken(patch, 'neg_room', b'\0\0\0'), ()),
            ('clear hook loses a register (H)', _broken(patch, 'neg_disp', b'\x26\x01'), ()),
            ('figure site not applied', no_site, ())]
    cols = [('cell address hook not applied (readers and painter see the visible map)', no_base, ()),
            ('cell address hook leaves bit 7 clear', _broken(patch, 'neg_b', b'\0\0'), ()),
            ('cell address hook sets bit 6, not 7', _broken(patch, 'neg_b', b'\xCB\xF2'), ()),
            ('painter store lands in the visible map', patch, ('painter_v',)),
            ('logic readers read the visible map', patch, ('reader_v',)),
            ('start-up copy removed', _no_copy(patch), ()),
            ('wipe: visible map store lost', _edit(patch, 'e_wipe', 0, 1), ()),
            ('wipe: shadow store lost', _edit(patch, 'e_wipe', 1, 3), ()),
            ('feature: visible map store lost', _edit(patch, 'e_feat', 0, 1), ()),
            ('feature: second shadow store lost', _edit(patch, 'e_feat', 8, 3), ()),
            ('map clear: visible map not filled', _edit(patch, 'e_clr', 5, 2), ()),
            ('map clear: shadow not filled', _edit(patch, 'neg_c', 13, 2), ()),
            ('marker: shadow store lost', _edit(patch, 'e_mark', 0, 1), ()),
            ('marker: second visible store lost', _edit(patch, 'neg_m', 0, 1), ()),
            ('colour cycle: shadow store lost', _edit(patch, 'e_cyc', 0, 1), ()),
            ('colour cycle: visible store lost', _edit(patch, 'neg_y2', 0, 1), ()),
            ('tile: shadow store lost', _edit(patch, 'e_tile', 0, 1), ()),
            ('tile: visible store lost', _edit(patch, 'neg_t', 2, 1), ()),
            ('tile: visible store to the wrong cell (RES 6)', _broken(patch, 'neg_t', b'\xCB\xB2'), ()),
            ('death flash (not in the recording): second visible store lost', _edit(patch, 'e_blast', 10, 1), ())]
    return figs + cols


class PlainPatch(tailplace.PlainAltrom):
    """The plain build: no hooks, the same tail restore (the game reads memory below the stack before writing it)."""
    uses_printer_buffer = True

    def apply(self, snap):
        self.tail_addr = tailplace.FALLBACK
        enginekit.restore_tail(self, snap)
        self.extra_banks = {self.PAGE // 2: self.page + bytes(8192)}


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = PlainPatch(True)
    zt.convert(z80, plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    bad = enginekit.restored_boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = enginekit.restored_boot_check(spr, z80, patch)
    say('Tail      : %d bytes at 0x%04X put back from the alt ROM before the game starts (tail restore)' % (patch.tail_restore_bytes, patch.tail_addr))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : sir_lancelot (one mover, XOR figures, sprites over the pixels the game draws, colour map shadowed)')
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % '; '.join('%s %s' % (k, v) for k, v in COLOUR_NAMES.items()))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=8)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure checks']:
            fails['no figure drawn: nothing verified'] = 1
        u = unit_tests(patch, states)
        u.update(attr_units(patch, states))
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nm, q, flags in negs:
            nc = verify(q, r, stop=min(quick or 1500, 1500), neg=flags)[0]
            if not any(k.endswith('!') for k in nc) and not any(k.endswith('FAIL!') for k in unit_tests(q, states[:5])) \
                    and not any(k.endswith('FAIL!') for k in attr_units(q, states[:5])):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q, _f in negs})
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d mover calls, %d figure hooks, %d clears, %d figure checks, '
            '%d sprite set checks, %d sprite pixels, most stack below SP %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['mover calls'], c['figure'], c['clear'],
                c['figure checks'], c['sprite set checks'], c['sprite pixels compared'], c['most stack below SP'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('Colour map: %s' % '; '.join('%s %d' % (k, v) for k, v in sorted(c.items()) if not k.endswith('!') and (
            k.startswith(('colour', 'frames checked', 'frames not', 'frames ended', 'frames the', 'cells', 'visible cells',
                          'painter', 'builder', 'propagation', 'episode')))))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
