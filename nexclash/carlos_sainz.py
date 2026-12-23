"""Carlos Sainz: Campeonato del Mundo de Rallies (Zigurat, 1990, 48K) - engine 'carlos_sainz': the road view drawn
again every frame. Facts and decisions: games/carlos_sainz.md; hooks: asm/carlos_sainz_hooks.asm.
"""
import collections
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck

T = sitetable.load('carlos_sainz')
S = T.site
CODE_PAGE, ROM_PAGE, COL_PAGE, BUF_PAGE, GFX_PAGE = 24, 25, 26, 28, 40
SITES = {   # name: (new opcode, hook symbol)
    'local.isr.jump': (0xC3, 'h_isr'),
    'local.loop.road': (0xCD, 'h_road'),
    'local.loop.copy': (0xCD, 'h_commit'),
    'local.plot.vector': (0xC3, 'h_plot'),
    'local.object.di': (0x00, None),
    'local.box.entry': (0xC3, 'h_box'),
    'local.stage.end.training': (0xCD, 'h_end1'),
    'local.stage.end.race': (0xCD, 'h_end2'),
}
NO_SPRITES = True                       # no colour clash (one ink on black): nothing becomes a sprite
scenery_map = scenerypaint.ula_map
RAM = hwaddr.BANK_SIZE
CMP = list(hooklib.CMP_R)               # every register, R included: the game takes random numbers from R
FAST = 6.5                              # 28 MHz's real factor with the read wait states (hooklib.NextModel)
T_LINE, NLINES = 224, 312
DEAD = 64                               # stack bytes below SP a hook may leave different
VIEW_W, VIEW_H, VIEW_Y, VIEW_X = 192, 128, 8, 8     # not-address: the road window on the screen, pixels
BEAM_TOP = 64 + VIEW_Y                  # lines from the interrupt to the window's first row
SITE = {S(n): n for n in SITES}
RETURNS = {'local.loop.road': 3, 'local.loop.copy': 3}      # the CALL sites: the event ends behind them
INTERIORS = {S(n) + k: S(n) for n, v in SITES.items() if v[1] for k in (1, 2)}
HANDLER, COPY, MAP, TILES, TABLE = (S('local.handler'), S('local.copy'), S('local.var.tile.map'), S('local.var.tiles'),
                                    S('local.var.sprite.table'))
CAM_X, CAM_Y, WIN_X, WIN_Y = (S('local.var.camera.x'), S('local.var.camera.y'), S('local.var.window.x'),
                              S('local.var.window.y'))
BUF_START, PLOT_X, PLOT_Y, CAR_PICTURE = (S('local.var.buffer.start'), S('local.var.plot.x'), S('local.var.plot.y'),
                                          S('local.var.car.picture'))
NPIC, MAXF = 25, 14
BUF_AT, S_END = 5 << 13, 8               # the buffer page's window (slot 5) and the field of a view state: its frame
GAME_PAGES = {10: 2, 11: 3, 4: 4, 5: 5, 0: 6, 1: 7}         # page -> the slot the game has it in
ON_TOGGLE = 'New view every frame'
ON_WHAT = 'the road drawn again every frame between the game\'s own views (off: the original look)'


def is_carlos_sainz(snap):
    return T.accepts(snap)


def load_profile():
    return enginekit.load_profile('carlos_sainz')


class Patch:
    name = 'Carlos Sainz: a new road view every frame'
    uses_printer_buffer = False
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, on=True):
        from .build import rom48
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.ven = bytes.fromhex(h['ven'])
        self.stub_extra = bytes.fromhex(h['setup'])
        lo, hi = self.syms['ven'], self.syms['ven_end']
        rom = rom48()
        if set(rom[lo:hi]) != {0xFF}:
            raise ValueError('the veneers would overwrite ROM code')
        self.slot1 = (ROM_PAGE, self.syms['regblock'])
        self.altrom = (lo, hi)
        self.ram = bytearray.fromhex(h['page'])
        self.ram[lo - 0x2000:hi - 0x2000] = self.ven
        self.ram[self.syms['v_on'] - 0x2000] = 1 if on else 0
        self.on = on
        self.page = bytearray(rom[0x2000:RAM])
        self.page[lo - 0x2000:hi - 0x2000] = self.ven
        cols = bytes.fromhex(h['cols'])
        self.extra_banks = {CODE_PAGE // 2: bytes(self.ram) + bytes(self.page),
                            COL_PAGE // 2: cols + bytes(RAM - len(cols))}
        self.sites = []
        for n, (op, sym) in SITES.items():
            k = 3 if sym else 1
            self.sites.append((S(n), T.expected(n)[:k], bytes((op,)) + (self.syms[sym].to_bytes(2, 'little') if sym else b'')))

    def apply(self, snap):
        if not is_carlos_sainz(snap):
            raise ValueError('Not the supported Carlos Sainz snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        n = RAM
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])


def build(source, destination, **kw):
    from . import z80tonex as zt
    p = Patch(**kw)
    zt.convert(str(source), str(destination), patch=p, quiet=True)
    return p


# ---- the view as the original draws it, at any pixel: the truth the hooks' views are compared with ------------------
FULL = (1 << VIEW_W) - 1


def _w(get, a):
    return get(a) | get(a + 1) << 8


def _s16(v):
    return v - 65536 if v & 0x8000 else v           # not-address: the sign bit of a word


def mirror(b):
    return int('{:08b}'.format(b)[::-1], 2)


def pictures(get):
    """[(rows, bytes, [(picture bits, mask bits) a row])] at index picture * 2 + turned, from the game's memory."""
    out = []
    for k in range(NPIC):
        p = _w(get, TABLE + 2 * k)
        held, p = p & 1, p & 0xFFFE                 # not-address: a mask
        h, n = get(p), get(p + 1) // 2
        rows = [[get(p + 2 + r * 2 * n + i) for i in range(2 * n)] for r in range(h)]
        turned = [[mirror(b) for b in reversed(r[:n])] + [mirror(b) for b in reversed(r[n:])] for r in rows]
        pair = [None, None]
        for t, rr in ((held, rows), (held ^ 1, turned)):
            pair[t] = (h, n, [(int.from_bytes(bytes(r[:n]), 'big'), int.from_bytes(bytes(r[n:]), 'big')) for r in rr])
        out += pair
    return out


class View:
    """What one pass of the drive loop shows: the map window, the camera, the figures (world pixels)."""
    def __init__(self, get, figs):
        self.map = bytes(get(MAP + i) for i in range(384))
        self.x, self.y = 4 * _w(get, CAM_X), _w(get, CAM_Y)
        self.ox, self.oy = 4 * _w(get, WIN_X), _w(get, WIN_Y)
        self.figs = list(figs)

    def holds(self, x, y):
        return self.ox <= x < self.ox + 192 and self.oy <= y < self.oy + 128


def part(d, k, m, step):
    """The hooks' own rounding of k / m of a way d."""
    if k == m:
        return d
    f = k * step >> 8
    v = (abs(d) * f + 128) >> 8
    return -v if d < 0 else v


def between(a, b, k, m, tiles, pics):
    """The view k steps of m from View a to View b -> 128 rows of 192 bits; k == m: view b itself."""
    step = 0xFFFF // m
    near = lambda d: -64 <= d < 64
    if not (near(b.x - a.x) and near(b.y - a.y)):
        if k < m:
            return None                             # no way between: the old view stays
        a = View.__new__(View)
        a.__dict__.update(b.__dict__)
    x, y = a.x + part(b.x - a.x, k, m, step), a.y + part(b.y - a.y, k, m, step)
    s = b if b.holds(x, y) else a if a.holds(x, y) else None
    if s is None:
        s = b
        x, y = min(max(x, b.ox), b.ox + 191), min(max(y, b.oy), b.oy + 127)
    buf = []
    for sy in range(VIEW_H):
        v, wy, wx = 0, y - s.oy + sy, x - s.ox
        for c in range(13):
            t = s.map[(wy >> 4) * 24 + (wx >> 4) + c] * 32 + (wy & 15) * 2
            v = v << 16 | tiles[t] << 8 | tiles[t + 1]
        buf.append(v >> 16 - (wx & 15) & FULL)
    here, other = (a, b) if 2 * k < m else (b, a)
    for i, (key, g, fx, fy) in enumerate(here.figs):
        if i < 2:
            q = other.figs[i] if i < len(other.figs) else None
        else:
            q = next((f for f in other.figs[2:] if f[0] == key), None)
        rel = i < 2
        place = lambda f, st: (f[2] - st.x, f[3] - st.y) if rel else (f[2], f[3])
        me = place((key, g, fx, fy), here)
        pa = pb = me
        if q is not None:
            o = place(q, other)
            if near(o[0] - me[0]) and near(o[1] - me[1]):
                pa, pb = (me, o) if here is a else (o, me)
        px, py = pa[0] + part(pb[0] - pa[0], k, m, step), pa[1] + part(pb[1] - pa[1], k, m, step)
        if not rel:
            px, py = px - x, py - y
        h, n, rows = pics[g]
        for r, (p, mk) in enumerate(rows):
            if 0 <= py + r < VIEW_H:
                mk ^= (1 << 8 * n) - 1
                sh = VIEW_W - px - 8 * n
                p, mk = (p << sh, mk << sh) if sh >= 0 else (p >> -sh, mk >> -sh)
                buf[py + r] = buf[py + r] & ~(mk & FULL) | p & FULL
    return buf


def game_view(get):
    """The window in the game's own back buffer."""
    p = _w(get, BUF_START)
    return [int.from_bytes(bytes(get(p + 27 * r + i) for i in range(24)), 'big') for r in range(VIEW_H)]


def row_addr(y):
    """The screen address of the window's first byte in window row y."""
    y += VIEW_Y
    return hwaddr.SCREEN | (y & 7) << 8 | (y & 0x38) << 2 | (y & 0xC0) << 5 | VIEW_X >> 3


WINDOW = {row_addr(y) + i: y for y in range(VIEW_H) for i in range(24)}


# ---- the machine a hook runs on ------------------------------------------------------------------------------------
class State:
    """What persists between hooks: the build's pages, the MMU, the Next's registers."""
    def __init__(self, patch):
        self.patch = patch
        bank = lambda p: bytearray(patch.extra_banks[p // 2][(p & 1) * 8192:(p & 1) * 8192 + 8192])
        self.pages = {p: bank(p) for p in (CODE_PAGE, COL_PAGE, COL_PAGE + 1)}
        self.pages[BUF_PAGE] = bytearray(8192)
        for p in range(GFX_PAGE, GFX_PAGE + 16):
            self.pages[p] = bytearray(8192)
        self.code = self.pages[CODE_PAGE]
        self.home = [255, 255, 10, 11, 4, 5, 0, 1]
        self.mmu = list(self.home)
        self.nr = {7: 0}
        self.sel, self.ports, self.romw = 0, [], 0
        self.rom = patch.rom0
        self.at = 0                                 # the video line at the event's start

    def nextreg(self, reg, val):
        if 0x50 <= reg <= 0x57:
            self.mmu[reg - 0x50] = val
        else:
            self.nr[reg] = val

    def v(self, sym, n=1):
        o = self.patch.syms[sym] - 0x2000
        return int.from_bytes(self.code[o:o + n], 'little')

    def put(self, sym, val, n=1):
        o = self.patch.syms[sym] - 0x2000
        self.code[o:o + n] = val.to_bytes(n, 'little')


class _Orig:
    """64K view of the live memory; writes stay in ov."""
    def __init__(self, get):
        self.get, self.ov = get, {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _Patched(_Orig):
    """The same through the MMU: the build's pages, the alt ROM, the patched site bytes. wr: (address, T) of every
    write to the road window."""
    def __init__(self, get, st, psite):
        _Orig.__init__(self, get)
        self.st, self.psite, self.wr, self.regs, self.clock = st, psite, [], None, None

    def __getitem__(self, a):
        st = self.st
        p = st.mmu[a >> 13]
        if p == 255:
            return st.patch.page[a - 0x2000] if a >= 0x2000 else st.rom[a]
        q = st.pages.get(p)
        if q is not None:
            return q[a & 0x1FFF]
        a = GAME_PAGES[p] << 13 | a & 0x1FFF
        v = self.ov.get(a)
        if v is None:
            v = self.psite.get(a)
            if v is None:
                v = self.get(a)
        return v

    def __setitem__(self, a, v):
        st = self.st
        p = st.mmu[a >> 13]
        if p == 255:
            st.romw += 1
            return
        q = st.pages.get(p)
        if q is not None:
            q[a & 0x1FFF] = v
            return
        a = GAME_PAGES[p] << 13 | a & 0x1FFF
        self.ov[a] = v
        if a in WINDOW:
            self.wr.append((a, self.clock[0]))


class _Ports:
    def __init__(self, clock=None, st=None):
        self.clock, self.st, self.ports = clock, st, []

    def read_port(self, regs, port):
        st = self.st
        if st is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            if st.sel in (0x1E, 0x1F):
                line = (st.at + int(self.clock[0]) // T_LINE) % NLINES
                return line >> 8 if st.sel == 0x1E else line & 0xFF
            return st.nr.get(st.sel, 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.st is not None and port == hwaddr.PORT_NEXT_REG_SELECT:
            self.st.sel = value
        else:
            self.ports.append((port & 0xFF, value))


def _sim():
    from .sk import rw_simulator
    return rw_simulator()


def _run(sim, stops, sp, clock, st=None, limit=3000000):
    """Until PC is in stops with SP = sp. clock[0]: real T at 3.5 MHz."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while n == 0 or R[24] not in stops or R[12] != sp:
        t = R[25]
        fast = st is not None and st.nr[7] == 3
        ops[mem[R[24]]]()
        clock[0] += (R[25] - t) / FAST if fast else R[25] - t
        n += 1
        if n > limit:
            return False
    return True


def event(patch, pc, get, R, st):
    """The original's and the patched code from this state to the site's end -> (failures, the patched memory view)."""
    from .simpool import machine
    from .z80n import install
    Sim = _sim()
    name = SITE[pc]
    if name in RETURNS:
        stops, sp = (pc + RETURNS[name],), R[12]
    elif name == 'local.isr.jump':
        stops, sp = (get(R[12]) | get(R[12] + 1) << 8,), R[12] + 2 & 0xFFFF
    elif name == 'local.plot.vector':
        stops, sp = (S('local.plotter'),), R[12]
    elif name == 'local.box.entry':
        stops, sp = (pc + 4,), R[12]
    else:
        stops, sp = (pc + len(patch.old[pc]),), R[12]
    fl = []
    o = _Orig(get)
    so = machine(Sim, o, list(R), 'cs-o')
    po = _Ports()
    so.set_tracer(po)
    if not _run(so, stops, sp, [0.0]):
        fl.append('original did not reach the end of the site')
    clock = [0.0]
    p = _Patched(get, st, patch.psite)
    p.clock = clock
    q = machine(Sim, p, list(R), 'cs-p')
    install(q, st.nextreg)
    pp = _Ports(clock, st)
    q.set_tracer(pp)
    speed, st.romw = st.nr[7], 0
    active = st.v('v_active')
    try:
        reached = _run(q, stops, sp, clock, st)
    except Exception as x:                          # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]], p
    if not reached:
        return fl + ['hook did not reach the end of the site'], p
    for i in CMP:
        if so.registers[i] != q.registers[i]:
            fl.append('register %d: original %04X, patched %04X' % (i, so.registers[i], q.registers[i]))
    if so.registers[26] != q.registers[26]:
        fl.append('interrupts: original %d, patched %d' % (so.registers[26], q.registers[26]))
    if st.romw:
        fl.append('hook wrote the ROM')
    if st.mmu != st.home:
        fl.append('MMU not restored: %s' % st.mmu)
    if st.nr[7] != (3 if st.v('v_active') else 0) or not active and not st.v('v_active') and st.nr[7] != speed:
        fl.append('speed: %d at the end' % st.nr[7])
    if po.ports != pp.ports:
        fl.append('port writes differ %s %s' % (po.ports[:3], pp.ports[:3]))
    top = R[12] + 2
    mine = active or st.v('v_active') and name != 'local.loop.copy'
    for a in set(o.ov) | set(p.ov):
        if top - DEAD <= a < top or mine and a in WINDOW:
            continue
        vo, vp = o.ov.get(a, get(a)), p.ov.get(a, get(a))
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    st.took = clock[0]
    return fl, p


def _prep(patch):
    from .build import rom48
    patch.rom0 = bytes(rom48())
    patch.psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    patch.old = {a: old for a, old, new in patch.sites}
    return patch


def make_pictures(patch, st, get):
    """The hooks' own setup (make): the figure pictures at every shift, from the game's memory."""
    from .simpool import machine
    from .z80n import install
    p = _Patched(get, st, patch.psite)
    p.clock = [0.0]
    st.mmu[1] = CODE_PAGE
    regs = [0] * 29
    regs[12], regs[24] = patch.syms['vi_stack'], patch.syms['make']
    q = machine(_sim(), p, regs, 'cs-p')
    install(q, st.nextreg)
    q.set_tracer(_Ports(p.clock, st))
    p[regs[12]], p[regs[12] + 1] = 0, 0
    ok = _run(q, (0,), regs[12] + 2, p.clock, st)
    st.mmu[1] = 255
    return ok and st.mmu == st.home and not p.ov


def torn(wr):
    """Rows of one copy the beam shows old and rows it shows new in the same frame -> True when both are there."""
    first, last = {}, {}
    for a, t in wr:
        y = WINDOW[a]
        first.setdefault(y, t)
        last[y] = t
    if len(first) != VIEW_H:
        return bool(first)
    new = [last[y] < (BEAM_TOP + y) * T_LINE for y in first]            # written before the beam got there
    old = [first[y] >= (BEAM_TOP + y + 1) * T_LINE for y in first]
    return not (all(new) or all(old))


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the recording. At every site: the patched code against the original's (registers incl. R, interrupts, all
    RAM but dead stack and the road window, ports, MMU, speed). At every interrupt of the drive loop: the view the
    engine put on the screen against the original's own drawing rules at that place (between), and at the end of each
    pass against the original's own back buffer; no copy torn by the beam. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    _prep(patch)
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    cnt = collections.Counter()

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            h.st = None
            c['segments'] += 1

        def reset(h):
            h.st = State(patch)
            if not make_pictures(patch, h.st, h.get):
                h.fail('the pictures were not made')
            h.pics = pictures(h.get)
            h.figs, h.a, h.b, h.next, h.due = [], None, None, None, None

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress and n % 500 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 4:
                ex[k].append((h.frame,) + tuple(info))

        def get(h, a):
            m = h.mem
            return m.m[a] if hasattr(m, 'm') else m[a]

        def before(h, pc):
            if pc in INTERIORS:
                cnt[pc] += 1
                return
            if pc not in SITE:
                return
            if h.st is None:
                h.reset()
            name = SITE[pc]
            c['site ' + name[6:]] += 1
            st = h.st
            R = list(h.R)
            if name == 'local.object.di':
                return                              # DI -> NOP: one byte, no hook
            if name == 'local.plot.vector':
                R[26] = 1                           # the build has no DI before an object (local.object.di)
            if not R[26] and name != 'local.isr.jump':
                h.fail('interrupts are off at a hook that turns them on', (name,))
            if collect and sum(1 for x in states if x[0] == pc) < collect and c['site ' + name[6:]] % 7 == 1:
                states.append((pc, R, bytes(h.get(a) for a in range(65536)), {k: bytes(v) for k, v in st.pages.items()},
                               dict(st.nr)))
            if name == 'local.loop.road':
                h.figs = []
            elif name == 'local.plot.vector' and len(h.figs) < MAXF:
                i = len(h.figs)
                g = h.get(CAR_PICTURE) if i < 2 else h.get((R[8] << 8 | R[9]) + 8)
                g = g * 2 + (h.get(TABLE + 2 * g) & 1)
                h.figs.append((i if i < 2 else R[9], g, 4 * (_s16(_w(h.get, PLOT_X)) + _w(h.get, WIN_X)),
                               _s16(_w(h.get, PLOT_Y)) + _w(h.get, WIN_Y)))
            was = st.v('v_active')
            if name == 'local.loop.copy' and was:
                st.put('v_budget', 28672, 2)        # the replay keeps the time: no wait here
            st.at = 0 if name == 'local.isr.jump' else h.R[25] // T_LINE % NLINES
            ready = st.v('v_ready')
            fl, p = event(patch, pc, h.get, R, st)
            c['T of ' + name[6:]] += int(st.took) if not fl else 0
            for k in fl:
                h.fail('%s: %s' % (name[6:], k.split(':')[0] if k.startswith(('memory', 'register')) else k), (k,))
            if fl:
                h.st = None                         # start clean at the next site
                return
            if name == 'local.loop.copy':
                v = View(h.get, h.figs)
                v.shown = game_view(h.get)
                if not was:
                    h.a = h.b = v
                else:
                    h.next = v
                    # the build hands a view over early and shows it at the original's time; the replay only comes here
                    # at that time, so the view is made due one pass later: every step between is then drawn
                    at = st.v('v_n', 2) - BUF_AT + S_END
                    st.pages[BUF_PAGE][at] = st.v('v_frame') + min(max(h.frame - h.last, 1), 9) & 0xFF
                h.last = h.frame
            elif name == 'local.isr.jump' and was:
                h.engine(ready, p)

        def engine(h, ready, p):
            st = h.st
            if ready:                               # last frame's view went to the screen
                if len({a for a, t in p.wr}) != len(WINDOW):
                    if st.v('v_ready'):
                        c['views put off (a long sound)'] += 1
                        return
                    h.fail('a view was not copied whole', (len(p.wr),))
                    return
                if torn(p.wr):
                    h.fail('a copy met the beam', (st.v('v_rel', 2),))
                got = [int.from_bytes(bytes(p.ov[row_addr(y) + i] for i in range(24)), 'big') for y in range(VIEW_H)]
                c['views compared'] += 1
                if got != h.due:
                    h.fail('view differs', (h.what, sum(bin(x ^ y).count('1') for x, y in zip(got, h.due))))
            elif p.wr:
                h.fail('the window was written with no view ready')
            k, m = st.v('v_k'), st.v('v_m')
            if h.next is not None and not st.v('v_pend'):
                h.a, h.b, h.next = h.b, h.next, None
                c['passes'] += 1
            if st.v('v_ready'):
                tiles = bytes(h.get(TILES + i) for i in range(8192))
                h.what = (k, m, h.a.x, h.a.y, h.b.x, h.b.y)
                h.due = between(h.a, h.b, k, m, tiles, h.pics)
                if k == m:
                    c['pass views equal to the original\'s buffer'] += h.due == h.b.shown
                    if h.due != h.b.shown:
                        h.fail('the last view of a pass is not the original\'s', h.what)

    c['frames'] = play_rzx(rzx_path, H(), stop=stop)
    for a, n in cnt.items():                        # a site's bytes entered in the middle
        c['entered inside a site at %04X!' % a] = n
    return (c, ex, states) if collect else (c, ex)
