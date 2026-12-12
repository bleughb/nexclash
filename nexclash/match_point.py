"""Match Point (Sinclair, 48K) - engine 'match_point': the figures as hardware sprites over the game's own pixels
(overlay). Facts and decisions: games/match_point.md; hooks: asm/match_point_hooks.asm; places: docs/sites/match_point.json.

One masked plotter (plotter.entry) draws every figure from an IX record (+2 x, +3 y, +4/5 old graphic, +6/7 old screen
address); the caller sets the new graphic (rows, width, data; one bit a pixel), a shift flag (x - 8), a second part (its
graphic, drawn rows-of-part-1 lower at x / 8) and an erase-only flag. The plotter erases the old image from a background
copy and ORs the new one. Six records: the two players, the ball, its shadow and two line judges. The hook at the entry
shows the new image as 16 x 16 sprite tiles (one colour a record) or hides them for an erase-only call; the screen build
hides all. Every pixel write stays the game's, so the game's logic is the original's (the game never reads figure pixels
back: its screen readers are the plotter's own erase and the scene copy).

The verify runs the game's OWN plotter on a copy whose screen and background read 0 and takes the pixels it stores as the
truth of each call: the sprites after the hook must show exactly those pixels.
"""
import collections
import copy
import os

from . import hwaddr, runchecks, sitetable
from .detectors import is_match_point      # noqa: F401  (the registry's detector)

T = sitetable.load('match_point')
S = T.site
PLOT = S('plotter.entry')
BUILD = S('local.screen.build')
BUILD_CALL = S('local.screen.build_call') + 4        # the CALL of the screen build inside the table's window
V_ADJ, V_PART2, V_HIDE = S('local.var.shift_adj'), S('local.var.part2'), S('local.var.hide')
V_GFX, V_GFX2 = S('local.var.gfx'), S('local.var.gfx2')
BG = 0x2303                                          # not-address: the background copy's distance from the screen
PLOT_LEN = 0x150                                     # not-address: the plotter's length (its RET is inside)
ROM_ORG = 0x386E                                     # not-address: the alt ROM image's free area
ALT_PAGE = 24
TAIL_ADDR = hwaddr.PRINTER_BUFFER
# figure records: (base slot, tiles across x down of part 1, base of part 2, tiles of part 2, palette offset, colour)
FIGURES = {
    S('local.record.player_near'): (0, (2, 2), 4, (2, 1), 15, 'bright white (players)'),
    S('local.record.player_far'): (6, (2, 2), 10, (2, 1), 15, 'bright white (players)'),
    S('local.record.shadow'): (12, (1, 1), 0, (0, 0), 7, 'white (the ball shadow, grey on the court)'),
    S('local.record.ball'): (13, (1, 1), 0, (0, 0), 14, 'bright yellow (the ball)'),
    S('local.record.judge_a'): (14, (2, 1), 0, (0, 0), 13, 'bright cyan (line judges)'),
    S('local.record.judge_b'): (16, (2, 1), 0, (0, 0), 13, 'bright cyan (line judges)'),
}
NSLOT = 18                                           # not-address: slots used
SITES = {   # addr: (opcode, hook symbol, resume point, kind)
    PLOT: (0xC3, 'h_plot', PLOT + 3, 'plot'),
    BUILD_CALL: (0xCD, 'h_build', BUILD, 'build'),
}
CMP = list(range(0, 13)) + [14] + list(range(16, 25)) + [26, 27]   # all registers but R, T, MEMPTR
DEAD = 200                                           # not-address: stack bytes below SP a hook may leave different


def load_profile():
    from . import enginekit
    return enginekit.load_profile('match_point')


def slots(rec):
    b1, (nx, ny), b2, (mx, my), _p, _c = FIGURES[rec]
    return list(range(b1, b1 + nx * ny)) + list(range(b2, b2 + mx * my))


class Patch:
    name = 'Match Point figures -> hardware sprites over the game\'s own pixels (altrom, stateless)'

    def __init__(self, prof=None, rom_code=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.tail_addr = TAIL_ADDR
        self.max_tail = 256
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:                  # not-address: the end of the ROM's free area
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, bytes([s[0]]) + self.syms[s[1]].to_bytes(2, 'little')) for a, s in SITES.items()]
        self.extra_banks = {}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Match Point patch expects the 48K snapshot')
        if not is_match_point(snap):
            raise ValueError('Not the supported Match Point snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        if any(ram[TAIL_ADDR - hwaddr.SCREEN:TAIL_ADDR - hwaddr.SCREEN + 256]):
            raise ValueError('printer buffer is not empty in this snapshot (tail site)')
        for a, new in self.sites:
            ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
        snap.banks[5] = bytes(ram[0:hwaddr.BANK_SIZE])
        snap.banks[2] = bytes(ram[hwaddr.BANK_SIZE:2 * hwaddr.BANK_SIZE])
        snap.banks[0] = bytes(ram[2 * hwaddr.BANK_SIZE:3 * hwaddr.BANK_SIZE])
        self.extra_banks = {12: self.page + bytes(8192)}      # not-address: the alt ROM image's bank, 8K page + pad


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


# ---------------------------------------------------------------------------------------------
# The Next's side: registers, sprite attributes and patterns
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self):
        self.nr = {}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)           # the sprite pattern memory is 16K
        self.patp = 0
        self.ports = []
        self.sel = 0                                     # NextReg select (port 0x243B)

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:                          # not-address: the sprite pattern port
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
        """Ink pixels of a visible 4-bit sprite in ULA coordinates, inside the 256 x 192 screen (the sprite clip window)."""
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
                    for xx, v in ((x + 2 * k, b >> 4), (x + 2 * k + 1, b & 15)):
                        if v and 0 <= xx < 256 and 0 <= y + j < 192:
                            out.add((xx, y + j))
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


# ---------------------------------------------------------------------------------------------
# One event: original and patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get = get
        self.ov = {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.SCREEN:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _Zero(_Ov):
    """The game's own memory with the screen and the background copy reading 0 (the truth run)."""

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if hwaddr.SCREEN <= a <= hwaddr.ATTR_END or hwaddr.SCREEN + BG <= a <= hwaddr.ATTR_END + BG:
            return 0
        return self.get(a)


class _OvP(_Ov):
    """The patched machine: alt ROM below 0x4000, site bytes patched."""

    def __init__(self, get, alt, psite):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.romw = alt, psite, 0

    def __getitem__(self, a):
        if a < hwaddr.SCREEN:
            return self.alt[a]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < hwaddr.SCREEN:
            self.romw += 1
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:   # NR 7 reads back the programmed speed (bits 1:0)
            return self.ns.nr.get(getattr(self.ns, 'sel', 0), 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _run(sim, stop, limit=300000, watch=None):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        if watch is not None:
            watch(R)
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


def _psite(patch):
    return {a + k: v for a, new in patch.sites for k, v in enumerate(new)}


def event(patch, pc, get, R, ns, alt, psite):
    """-> (failures, hook T (patched minus original)). The patched hook changes ns (the Next's state)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop = SITES[pc][2]
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    p = _OvP(get, alt, psite)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    speed = ns.nr.get(7, 0)
    sp0 = R[12]
    iy, ir = (R[10], R[11]), R[13]
    bad = []

    def watch(Rg):                                       # interrupt safety after every hook instruction
        if (Rg[10], Rg[11]) != iy or Rg[13] != ir:
            bad.append('IY or I changed inside the hook')
        if Rg[12] < sp0 - DEAD:
            bad.append('hook used more than %d bytes of stack' % DEAD)
    try:
        reached = _run(sp, stop, watch=watch)
    except Exception as x:                               # a broken hook running away (a negative control)
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, 0
    if not reached:
        fl.append('hook did not reach the resume point')
        return fl, 0
    fl += sorted(set(bad))
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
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
        if top - DEAD <= a < top and (a in p.ov or a in o.ov):          # dead stack below the live SP
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    return fl, sp.registers[25] - so.registers[25]


def truth(get, R):
    """What the game's own plotter stores for this call: run it from the state R on a copy whose screen and background
    read 0 and take the pixels it leaves. -> (pixel set, bytes of the zero run that were stored)."""
    from .simpool import machine
    Sim = _rw()
    z = _Zero(get)
    sim = machine(Sim, z, list(R), 't')
    sim.set_tracer(_Ports(ports=[]))
    sp = R[12]
    ret = get(sp) | get(sp + 1) << 8
    Rg, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not (Rg[24] == ret and Rg[12] == sp + 2):
        ops[mem[Rg[24]]]()
        n += 1
        if n > 100000:                                   # not-address: instruction budget of one plot
            return None
    layer = {a: v for a, v in z.ov.items() if hwaddr.SCREEN <= a <= hwaddr.SCREEN_END and v}
    return layer_pixels(layer), (ret, sp + 2)


def parts(get, ix):
    """The call's parts from the game's variables: [(column, width, rows)] - what the plotter will draw where."""
    out = []
    x, y = get(ix + 2), get(ix + 3)
    g = get(V_GFX) | get(V_GFX + 1) << 8
    adj = get(V_ADJ)
    col = (((x - 8) & 255) if adj else x) >> 3
    out.append((col, get(g + 1), get(g)))
    if get(V_PART2):
        g2 = get(V_GFX2) | get(V_GFX2 + 1) << 8
        out.append((x >> 3, get(g2 + 1), get(g2)))
    return out


def plot_failures(ns, get, R, tr):
    """The sprites of the record at R[8:10] (IX) against the truth pixels tr of the call just run: -> failures."""
    ix = R[8] << 8 | R[9]
    fl = []
    if ix not in FIGURES:
        return ['plotter called with an unknown record']
    sl = slots(ix)
    got = set()
    for s in sl:
        ns.pixels(s, got)
    spill = 0
    if not get(V_HIDE):
        spill = max([max(0, c + w - 32) for c, w, r in parts(get, ix)] or [0])
    want = {p for p in tr if not p[0] < 8 * spill}
    if got != want:
        fl.append('sprites != plotter pixels (missing %s, extra %s)' % (sorted(want - got)[:3], sorted(got - want, key=str)[:3]))
    pal = FIGURES[ix][4]
    for s in sl:
        if ns.visible(s) and ns.attr[s][2] >> 4 != pal:
            fl.append('slot %d palette offset %d, expected %d' % (s, ns.attr[s][2] >> 4, pal))
    for s in range(NSLOT, 128):
        if ns.visible(s):
            fl.append('slot %d shown' % s)
    return fl


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, units=None):
    """Replay the RZX on the original; an event at every plot and screen build: the patched hook against the original's
    code (registers, memory, ports, speed) and the sprites against the plotter's own pixels. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    psite = _psite(patch)
    seen = set()
    states = []
    slot_of = {s: ix for ix in FIGURES for s in slots(ix)}
    shapes = collections.Counter()

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.ns = NextState()
            h.pend = None
            h.frame_t = 0

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if h.frame_t:
                c['frame hook T max'] = max(c['frame hook T max'], h.frame_t)
                h.frame_t = 0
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
                return
            if not hwaddr.SCREEN <= a <= hwaddr.SCREEN_END or PLOT <= pc < PLOT + PLOT_LEN:
                return
            c['screen writes by other code'] += 1       # scene, text, board: not figures; sprites over them are the design

        def before(h, pc):
            if pc in SITES:
                h.event(pc)
            elif h.pend and pc == h.pend[0] and h.R[12] == h.pend[1]:
                h.lit()

        def event(h, pc):
            R, get = h.R, h.get
            kind = SITES[pc][3]
            c[kind] += 1
            ns = h.ns
            before = [list(a) for a in ns.attr]
            fl, t = event(patch, pc, get, R, ns, alt, psite)
            c['hook T (28 MHz, patched minus original)'] += t
            h.frame_t += t
            for k in fl:
                h.fail('%s: %s' % (kind, k))
            if kind == 'build':
                shown = [i for i in range(128) if ns.visible(i)]
                if shown:
                    h.fail('screen build left sprites shown', (shown[:4],))
                if collect and not any(k[0] is None for k in states):
                    states.append((None, list(R), bytes(get(a) for a in range(65536))))
                return
            ix = R[8] << 8 | R[9]
            tr = truth(get, R)
            if tr is None:
                h.fail('plot: truth run did not finish')
                return
            tr, h.pend = tr[0], (tr[1][0], tr[1][1], ix)
            for k in plot_failures(ns, get, R, tr):
                h.fail('plot: ' + k)
            if ix in FIGURES:
                own = set(slots(ix))
                for i in range(128):
                    if i not in own and ns.attr[i] != before[i]:
                        h.fail('plot: a sprite of another record changed', (i, ix))
                        break
                c['sprite pixels compared'] += len(tr)
                key = (ix, tuple((w, r) for _c, w, r in parts(get, ix)), bool(get(V_HIDE)))
                shapes[key] += 1
                if get(V_HIDE):
                    c['erase-only plots'] += 1
                if collect and key not in keys and sum(1 for k in keys if k[0] == ix) < collect:
                    keys.add(key)
                    states.append((ix, list(R), bytes(get(a) for a in range(65536))))
            c['plot checks'] += 1

        def lit(h):
            """At the plotter's return every sprite pixel of the record is lit on the screen (its own OR draw was last)."""
            ix = h.pend[2]
            h.pend = None
            get = h.get
            c['returns'] += 1
            px = set()
            for s in slots(ix) if ix in FIGURES else ():
                h.ns.pixels(s, px)
            for x, y in px:
                a = hwaddr.SCREEN | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)
                if not get(a) & (0x80 >> (x & 7)):
                    h.fail('sprite pixel not lit on the screen at the plotter return', (x, y, ix))
                    return
            c['sprite pixels lit on the screen'] += len(px)

    keys = set()
    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    c['record shapes'] = len(shapes)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Unit cases: shapes and positions the recording does not reach; every site at four CPU speeds
# ---------------------------------------------------------------------------------------------

def _plot_case(patch, alt, psite, st, x, y, adj, p2, hide, speed):
    ix, R, mem = st
    m = bytearray(mem)
    m[ix + 2], m[ix + 3] = x, y
    m[V_ADJ], m[V_PART2], m[V_HIDE] = adj, p2 and mem[V_PART2], hide     # a second part only where the call had one
    ns = NextState()
    ns.nr[7] = speed
    for i in range(NSLOT):                               # shown before: a hidden result must hide it
        ns.attr[i] = [9, 9, 0, 0xC0 | i, 0x80]
    R2 = list(R)
    R2[24] = PLOT
    get = m.__getitem__
    fl, _t = event(patch, PLOT, get, R2, ns, alt, psite)
    tr = truth(get, R2)
    if tr is None:
        return fl + ['truth run did not finish']
    return fl + plot_failures(ns, get, R2, tr[0])


def unit_tests(patch, states, neg=True):
    c = collections.Counter()
    alt = _alt(patch)
    psite = _psite(patch)
    pos = ((0, 0), (7, 100), (8, 60), (100, 20), (231, 150), (248, 188), (255, 40), (255, 190))
    pos2 = ((16, 19), (24, 100), (100, 40), (200, 150))      # the players: where the recording reaches (x 15-197), no wrap
    k = 0
    for st in states:
        if st[0] is None:
            continue
        for x, y in (pos2 if FIGURES[st[0]][3] != (0, 0) else pos):
            for adj, p2, hide in ((0, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1)):
                if not (adj or p2 or hide) and (x + y) % 3:
                    continue
                k += 1
                bad = _plot_case(patch, alt, psite, st, x, y, adj, p2, hide, k % 4)
                kind = 'plot case (erase only)' if hide else 'plot case'
                c[kind + (' FAIL!' if bad else ' ok')] += 1
                if bad and c['  example'] < 3:
                    c['  example'] += 1
                    c['  %s %04X x=%d y=%d adj=%d p2=%d: %s' % (kind, st[0], x, y, adj, p2, bad[:2])] += 1
    for n, st in enumerate([s for s in states if s[0] is None][:2]):
        for speed in range(4):
            R, mem = list(st[1]), st[2]
            R[24] = BUILD_CALL
            ns = NextState()
            ns.nr[7] = speed
            for i in range(NSLOT):                       # every slot the engine uses shown first
                ns.attr[i] = [9, 9, 0, 0xC0 | i, 0x80]
            fl, _t = event(patch, BUILD_CALL, mem.__getitem__, R, ns, alt, psite)
            bad = list(fl) + ['sprite %d left shown' % i for i in range(128) if ns.visible(i)][:2]
            c['build hook' + (' FAIL!' if bad else ' ok')] += 1
            if bad and c['  example'] < 3:
                c['  example'] += 1
                c['  build hook, state %d, speed %d: %s' % (n, speed, bad[:2])] += 1
    # the asm's record table is the python table
    a = patch.syms['rectab'] - ROM_ORG
    ok = True
    for i, (rec, (b1, (nx, ny), b2, (mx, my), pal, _name)) in enumerate(FIGURES.items()):
        e = patch.rom_code[a + 9 * i:a + 9 * i + 9]
        want = bytes((rec & 255, rec >> 8, b1, nx, ny, b2, mx, my, pal << 4))
        ok = ok and e == want
    c['record table' + (' ok' if ok else ' FAIL!')] += 1
    return c


def _broken(patch, sym, new, off=0):
    q = copy.copy(patch)
    a = patch.syms[sym] - ROM_ORG + off
    code = bytearray(patch.rom_code)
    code[a:a + len(new)] = new
    q.rom_code = bytes(code)
    page = bytearray(patch.page)
    page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
    q.page = bytes(page)
    return q


def negative_patches(patch):
    no_plot = copy.copy(patch)
    no_plot.sites = [s for s in patch.sites if s[0] != PLOT]
    no_build = copy.copy(patch)
    no_build.sites = [s for s in patch.sites if s[0] != BUILD_CALL]
    return [('hook leaves the CPU at 28 MHz', _broken(patch, 'neg_spd', b'\xF1\x00\x00\x00')),
            ('sprites one row low', _broken(patch, 'neg_y', b'\x11\x21\x00')),
            ('sprites one pixel right', _broken(patch, 'neg_x', b'\x11\x21\x00')),
            ('erase-only call not hidden', _broken(patch, 'neg_hide', b'\x00\x00')),
            ('second part never shown', _broken(patch, 'neg_p2', b'\x00\x00\x00')),
            ('screen build leaves the sprites', _broken(patch, 'neg_build', b'\x00\x00\x00')),
            ('hook loses a register (E)', _broken(patch, 'neg_disp', b'\xDD\x5E\x05')),
            ('ink lost in the pattern table', _broken(patch, 'nibtab', b'\x00\x00', 2)),
            ('wrong palette for a record', _broken(patch, 'rectab', b'\x10', 8)),
            ('plot site not applied', no_plot),
            ('screen build site not applied', no_build)]


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : match_point (one masked plotter, figures as sprites over the game\'s own pixels)')
    ok, patch = build(str(z80), str(out), name, say)
    say('Colours   : %s' % '; '.join(sorted({v[5] for v in FIGURES.values()})))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=14)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['plot checks'] or not c['sprite pixels compared']:
            fails['no figure plotted: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nm, q in negs:
            nc = verify(q, r, stop=min(quick or 1500, 1500))[0]
            if not any(k.endswith('!') for k in nc) and not any(k.endswith('FAIL!') for k in unit_tests(q, states[::3][:8])):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negs})
        runchecks.measured(runchecks.RUN, 'plot events compared with the plotter\'s own pixels', c['plot checks'], sum(
            v for k, v in c.items() if k.endswith('!')))
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        fr = max(c['frames'], 1)
        say('Pace      : hook time per frame mean %.0f T at 28 MHz (about %.0f T at 3.5 MHz), worst frame %d T; frame 69888 T' % (
            c['hook T (28 MHz, patched minus original)'] / fr, c['hook T (28 MHz, patched minus original)'] / fr / 6.5,
            c['frame hook T max']))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d plots, %d screen builds, %d erase-only, %d sprite pixels compared, %d lit at return, '
            '%d screen writes by other code -> %s' % (
                os.path.basename(str(r)), c['frames'], c['plot'], c['build'], c['erase-only plots'], c['sprite pixels compared'],
                c['sprite pixels lit on the screen'], c['screen writes by other code'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
