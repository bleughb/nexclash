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
    'local.loop.pause': (0xCA, 'h_wait'),
    'local.loop.over': (0xC3, 'h_wait'),
    'local.box.entry': (0xC3, 'h_box'),
    'local.stage.end.training': (0xCD, 'h_end1'),
    'local.stage.end.race': (0xCD, 'h_end2'),
}
AT = {'local.loop.over': 3}             # the patched instruction's place in its site
NO_SPRITES = True                       # no colour clash (one ink on black): nothing becomes a sprite
scenery_map = scenerypaint.ula_map
RAM = hwaddr.BANK_SIZE
CMP = list(hooklib.CMP_R)               # every register, R included: the game takes random numbers from R
FAST = 6.5                              # 28 MHz's real factor with the read wait states (hooklib.NextModel)
T_LINE, NLINES = 224, 312
DEAD = 64                               # stack bytes below SP a hook may leave different
VIEW_W, VIEW_H, VIEW_Y, VIEW_X = 192, 128, 8, 8     # not-address: the road window on the screen, pixels
BEAM_TOP = 64 + VIEW_Y                  # lines from the interrupt to the window's first row
SITE = {S(n) + AT.get(n, 0): n for n in SITES}
RETURNS = {'local.loop.road': 3, 'local.loop.copy': 3}      # the CALL sites: the event ends behind them
INTERIORS = {a + k: a for a in SITE for k in (1, 2)}
HANDLER, COPY, MAP, TILES, TABLE = (S('local.handler'), S('local.copy'), S('local.var.tile.map'), S('local.var.tiles'),
                                    S('local.var.sprite.table'))
CAM_X, CAM_Y, WIN_X, WIN_Y = (S('local.var.camera.x'), S('local.var.camera.y'), S('local.var.window.x'),
                              S('local.var.window.y'))
BUF_START, PLOT_X, PLOT_Y, CAR_PICTURE = (S('local.var.buffer.start'), S('local.var.plot.x'), S('local.var.plot.y'),
                                          S('local.var.car.picture'))
NPIC, MAXF = 25, 14
TIME_MOST = 0x3000                      # not-address: lines of time a wait is given at most (ENOUGH in the hooks)
MIN_FRAMES = 1900                       # the recording's first drive loop pass is at frame 1455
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
            k = AT.get(n, 0)
            self.sites.append((S(n) + k, T.expected(n)[k:k + 3], bytes((op,)) + self.syms[sym].to_bytes(2, 'little')))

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
        held, p = p & 1, p & 0xFFFE                 # not-address: a bit mask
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
            qa, qb = (me, o) if here is a else (o, me)
            if near(qb[0] - qa[0]) and near(qb[1] - qa[1]):
                pa, pb = qa, qb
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
    elif name in ('local.isr.jump', 'local.plot.vector'):       # to the caller (the plotter is run in both)
        stops, sp = (get(R[12]) | get(R[12] + 1) << 8,), R[12] + 2 & 0xFFFF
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
            if name in ('local.loop.pause', 'local.loop.over'):
                return                              # the game's own wait for a key inside: key_cases
            st = h.st
            R = list(h.R)
            objects = name == 'local.plot.vector' and st.v('v_ncap') >= 2
            if name != 'local.isr.jump' and R[26] == objects:
                h.fail('interrupts: not as this hook expects them', (name, R[26]))
            if collect and sum(1 for x in states if x[0] == pc) < collect and c['site ' + name[6:]] % 7 == 1:
                states.append((pc, R, bytes(h.get(a) for a in range(65536)), {k: bytes(v) for k, v in st.pages.items()},
                               dict(st.nr)))
            if h.stopped(name):
                return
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
                st.put('v_budget', 28672, 2)        # not-address: lines of time given; the replay keeps the time: no wait here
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

        def stopped(h, name):
            """The engine is on at a message box or a stage's end: that hook waits for interrupts (stop_cases runs it)."""
            st = h.st
            if name[6:15] not in ('box.entry', 'stage.end') or not st.v('v_active'):
                return False
            c['stops with the engine on (run by stop_cases)'] += 1
            h.st, h.a, h.b, h.next = None, None, None, None
            return True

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


# ---- cases the recording does not reach, and broken builds -----------------------------------------------------------
def _call(patch, st, get, sym, clock=None, regs=None, ints=False, limit=3000000, fast=None):
    """Run a routine of the code page (CODE_PAGE at slot 1) to its RET -> (reached, the memory view, registers)."""
    from .simpool import machine
    from .z80n import install
    p = _Patched(get, st, patch.psite)
    clock = clock if clock is not None else [0.0]
    p.clock = clock
    R = [0] * 29
    R[12], R[24] = patch.syms['vi_stack'], patch.syms[sym]
    st.mmu[1] = CODE_PAGE
    q = machine(_sim(), p, R, 'cs-p')
    install(q, st.nextreg)
    q.set_tracer(_Ports(clock, st))
    p[R[12]], p[R[12] + 1] = 0, 0
    global FAST
    keep, FAST = FAST, fast or FAST
    try:
        ok = _run(q, (0,), R[12] + 2, clock, st, limit)
    except Exception:                               # a broken hook (a negative control)
        ok = False
    finally:
        FAST = keep
    st.mmu[1] = 255
    return ok, p


def _state_from(rec):
    """A collected machine state -> (get, State)."""
    pc, R, mem, pages, nr = rec
    return pc, list(R), mem.__getitem__, pages, dict(nr)


def _load(patch, pages, nr):
    st = State(patch)
    for k, v in pages.items():
        if k == CODE_PAGE:                          # the variables of the state, the code of this patch
            o = patch.syms['v_r'] - 0x2000
            st.pages[k][o:patch.syms['ven'] - 0x2000] = v[o:patch.syms['ven'] - 0x2000]
        else:
            st.pages[k][:] = v
    st.nr = nr
    return st


def view_cases(patch, states, n=160, seed=1, trace=None):
    """Made-up passes: any step of any length, a camera that crosses the map window's edges both ways or jumps, up to 14
    figures partly or wholly outside: the engine's view against between()."""
    import random
    c = collections.Counter()
    rnd = random.Random(seed)
    base = [s for s in states if SITE[s[0]] == 'local.loop.copy' and s[3][CODE_PAGE][patch.syms['v_active'] - 0x2000]]
    if not base:
        c['view cases: no state!'] += 1
        return c
    for i in range(n):
        pc, R, get, pages, nr = _state_from(base[i % len(base)])
        st = _load(patch, pages, nr)
        nr[7] = 3
        tiles = bytes(get(TILES + k) for k in range(8192))
        pics = pictures(get)
        codes = sorted(set(get(MAP + k) for k in range(384)))
        vs = []
        ox, oy = 192 * rnd.randint(1, 15), 128 * rnd.randint(1, 20)
        x, y = ox + rnd.randint(0, 191), oy + rnd.randint(0, 127)
        far = 150 if i % 16 == 15 else 40
        for j in range(2):
            v = View.__new__(View)
            v.x, v.y = x, y
            v.ox, v.oy = x // 192 * 192, y // 128 * 128
            v.map = bytes(rnd.choice(codes) for _ in range(384))
            v.figs = []
            for k in range(rnd.choice((2, 3, 5, 9, 14))):
                prev = vs[0].figs[k] if j and k < len(vs[0].figs) else None
                if prev and rnd.random() < .8:
                    fx, fy, key = prev[2] + rnd.randint(-48, 48), prev[3] + rnd.randint(-30, 30), prev[0]
                else:
                    fx, fy, key = x + rnd.randint(-90, 210), y + rnd.randint(-50, 150), k if k < 2 else 20 + rnd.randint(0, 99)
                v.figs.append((key, rnd.randint(0, 2 * NPIC - 1), fx & 0xFFFC, fy))     # not-address: a bit mask
            seen, figs = set(), []
            for f in v.figs:
                if f[0] not in seen:
                    figs.append(f)
                seen.add(f[0])
            v.figs = figs
            vs.append(v)
            x, y = max(0, x + rnd.randint(-far, far)), max(0, y + rnd.randint(-far // 2, far // 2))
        a, b = vs
        m = rnd.choice((1, 2, 3, 5, 7, 8, 11, 14, 23, 40))
        buf = st.pages[BUF_PAGE]
        for slot, v in ((0, a), (1, b)):
            at = 0x1200 + 0x200 * slot              # not-address: the states in the buffer page
            buf[at:at + 384] = v.map
            f = at + 384
            buf[f:f + 11] = b''.join((q & 0xFFFF).to_bytes(2, 'little') for q in (v.x, v.y, v.ox, v.oy)) \
                + bytes((m if slot else 0, 0, len(v.figs)))
            for k, (key, g, fx, fy) in enumerate(v.figs):
                buf[f + 16 + 6 * k:f + 22 + 6 * k] = bytes((key, g)) + (fx & 0xFFFF).to_bytes(2, 'little') \
                    + (fy & 0xFFFF).to_bytes(2, 'little')
        base_at = BUF_AT + 0x1200 + 384             # not-address: the first state's fields
        st.put('v_a', base_at + 0x400, 2)
        st.put('v_b', base_at, 2)
        st.put('v_n', base_at + 0x200, 2)
        st.put('v_frame', 0)
        st.mmu[5] = BUF_PAGE
        ok, p = _call(patch, st, get, 'segment')
        k = rnd.randint(1, m)
        st.put('v_k', k)
        want = between(a, b, k, m, tiles, pics)
        c['view cases'] += 1
        if want is None:
            c['view cases, a jump'] += 1
            if not st.v('v_jump'):
                c['a jump was not seen!'] += 1
            continue
        ok2, p = _call(patch, st, get, 'view')
        if not ok or not ok2:
            c['a view case did not end!'] += 1
            continue
        src, sh = st.v('v_src', 2) - BUF_AT, st.v('v_shift')
        got = [int.from_bytes(buf[src + 32 * r:src + 32 * r + 25], 'big') >> 8 - sh & FULL for r in range(VIEW_H)]
        if got != want:
            c['view case differs!'] += 1
            if trace:
                trace(locals())
        if not (a.holds(*_at(a, b, k, m)) or b.holds(*_at(a, b, k, m))):
            c['view cases, across a corner of the map window'] += 1
    return c


def _at(a, b, k, m):
    s = 0xFFFF // m
    return a.x + part(b.x - a.x, k, m, s), a.y + part(b.y - a.y, k, m, s)


def beam_cases(patch, states):
    """The copy begun at every part of the frame, at both 28 MHz factors: never half of it shown."""
    c = collections.Counter()
    base = [s for s in states if SITE[s[0]] == 'local.loop.copy' and s[3][CODE_PAGE][patch.syms['v_active'] - 0x2000]]
    for rel in range(0, 200, 6):
        for fast in (6.5, 8.0):
            if not base:
                break
            pc, R, get, pages, nr = _state_from(base[0])
            st = _load(patch, pages, nr)
            nr[7] = 3
            for s, v in (('v_ready', 1), ('v_dirty', 0), ('v_pend', 0), ('v_k', 1), ('v_m', 1), ('v_ctime', 60)):
                st.put(s, v)
            st.put('vi_l0', 0, 2)
            st.put('v_rel', rel, 2)
            ok, p = _call(patch, st, get, 'engine', clock=[float(rel * T_LINE)], fast=fast)
            c['beam cases'] += 1
            if not ok or len({a for a, t in p.wr}) != len(WINDOW):
                c['a copy did not end!'] += 1
            elif torn(p.wr):
                c['a copy met the beam!'] += 1
    if not base:
        c['beam cases: no state!'] += 1
    return c


def stop_cases(patch, states):
    """A message box or the end of a stage with the engine on, at every kind of moment, interrupts coming: the last view
    whole on the screen, registers kept, the engine off, the game's speed back."""
    from .simpool import machine
    from .z80n import install
    c = collections.Counter()
    base = [s for s in states if SITE[s[0]] == 'local.loop.copy' and s[3][CODE_PAGE][patch.syms['v_active'] - 0x2000]]
    for i, (sym, end) in enumerate((s, e) for s in ('h_box', 'h_end1', 'h_end2') for e in range(4)):
        if not base:
            c['stop cases: no state!'] += 1
            break
        pc, R, mem, pages, nr = base[i % len(base)]
        get = mem.__getitem__
        st = _load(patch, pages, nr=dict(nr))
        st.nr[7] = 3
        tiles, pics = bytes(get(TILES + k) for k in range(8192)), pictures(get)
        pend, k = end & 1, (1, st.v('v_m'))[end >> 1]
        st.put('v_pend', pend)
        st.put('v_k', k)
        st.put('v_ready', 0)
        want = _stored(st, 'v_n' if pend else 'v_b')
        want = between(want, want, 1, 1, tiles, pics)
        R = list(R)
        R[24], R[26] = patch.syms[sym], 1
        clock = [100.0 * T_LINE]
        p = _Patched(get, st, patch.psite)
        p.clock = clock
        q = machine(_sim(), p, R, 'cs-p')
        install(q, st.nextreg)
        q.set_tracer(_Ports(clock, st))
        stop = {'h_box': S('local.box.entry') + 4}.get(sym, get(R[12]) | get(R[12] + 1) << 8)
        rr, frame = q.registers, NLINES * T_LINE
        n, nxt = 0, frame
        while (rr[24] != stop or st.mmu != st.home) and n < 2000000:      # (the columns' code lies there too)
            t = rr[25]
            q.opcodes[p[rr[24]]]()
            clock[0] += (rr[25] - t) / FAST if st.nr[7] == 3 else rr[25] - t
            n += 1
            if clock[0] >= nxt:
                nxt += frame
                if rr[26]:
                    q.accept_interrupt(rr, p, 0)
        c['stop cases'] += 1
        got = [int.from_bytes(bytes(p[row_addr(y) + j] for j in range(24)), 'big') for y in range(VIEW_H)]
        if rr[24] != stop:
            c['a stop did not end!'] += 1
        elif got != want:
            c['a stop left another view!'] += 1
        elif st.v('v_active') or st.nr[7] or st.mmu != st.home or not rr[26]:
            c['a stop left the engine on!'] += 1
        elif any(rr[k] != R[k] for k in CMP if k not in (0, 8, 9, 12, 15, 24)):
            c['a stop changed a register!'] += 1
    return c


def _stored(st, sym):
    """A view state of the buffer page as a View."""
    b, f = st.pages[BUF_PAGE], st.v(sym, 2) - BUF_AT
    w = lambda o: b[f + o] | b[f + o + 1] << 8
    v = View.__new__(View)
    v.map = bytes(b[f - 384:f])
    v.x, v.y, v.ox, v.oy = w(0), _s16(w(2)), w(4), w(6)
    v.figs = [(b[f + 16 + 6 * k], b[f + 17 + 6 * k], _s16(w(18 + 6 * k)), _s16(w(20 + 6 * k))) for k in range(b[f + 10])]
    return v


def play_case(patch, z80, frames=1100, start='1 then 1 then SPACE then SPACE then SPACE', keys=('Q',)):
    """The whole build and the original played with the same keys from the menu into a stage (the toolkit's Next model,
    interrupts on): the same game at every pass (all variables, registers), every view of the original shown exactly,
    how often the picture changes, and the time a pass takes."""
    import tempfile
    from . import pacerun
    c = collections.Counter()
    pas, first = S('local.loop.copy') + 3, S('local.loop.road')
    got = {}
    with tempfile.TemporaryDirectory() as tmp:
        nex = os.path.join(tmp, 'play.nex')
        from . import z80tonex as zt
        zt.convert(str(z80), nex, None, True, quiet=True, patch=patch)
        for who in ('original', 'build'):
            if who == 'build':
                sim, st = pacerun.converted_sim(nex, pacerun.snapshot_of(z80).pc)
            else:
                (sim, _), st = pacerun.original_sim(z80), None
            R, m, now, rows, passes = sim.registers, sim.memory, [0], [], []
            ld = sim.opcodes[0x3A]

            def at_pass(ld=ld, R=R, m=m, now=now, passes=passes):
                if R[24] == pas:
                    passes.append((now[0], bytes(m[a] for a in range(CAM_X, CAM_Y + 2)),
                                   bytes(m[a] for a in range(S('local.var.game.first'), S('local.var.game.last'))),
                                   tuple(R[k] for k in range(12)), _screen(m, R)))
                ld()
            sim.opcodes[0x3A] = at_pass

            def frame(f, counts, m=m, now=now, rows=rows, R=R):
                now[0] = f
                rows.append(_screen(m, R))
            pacerun.run(sim, frames, keys=pacerun.schedule(pacerun.start_keys(start), list(keys), 200), st=st, on_frame=frame)
            got[who] = passes, rows
    (po, ro), (pb, rb) = got['original'], got['build']
    n = min(len(po), len(pb))
    same = next((i for i in range(n) if po[i][1:4] != pb[i][1:4]), n)
    c['play: passes compared'] = n
    if same < n or n < 20:
        c['play: another game from pass %d!' % same] += 1
        return c
    missing = 0
    for i in range(1, n - 2):
        if po[i][4] not in rb[max(0, pb[i][0] - 3):pb[i][0] + 40]:
            missing += 1
    c['play: original views shown exactly'] = n - 3 - missing
    if missing:
        c['play: original views never shown!'] = missing
    fo, fb = po[n - 1][0] - po[1][0], pb[n - 1][0] - pb[1][0]
    c['play: pace, thousandths of the original'] = round(1000 * fo / max(fb, 1))
    if not 0.96 <= fo / max(fb, 1) <= 1.03:
        c['play: pace!'] += 1
    seen = lambda rows, a, b: sum(1 for i in range(a, b) if rows[i] != rows[i - 1])
    c['play: new pictures in %d frames, original' % fo] = seen(ro, po[1][0], po[n - 1][0])
    c['play: new pictures in %d frames, build' % fb] = seen(rb, pb[1][0], pb[n - 1][0])
    return c


def cost_cases(patch, states):
    """What a pass is said to cost, for every length of a pass or a pause the 16-bit line clock can show, every time the
    road can take and every factor: never more than the time a wait is given at most, or the game would stand still."""
    from .simpool import machine
    from .z80n import install
    c = collections.Counter()
    base = [s for s in states if SITE[s[0]] == 'local.loop.copy' and s[3][CODE_PAGE][patch.syms['v_active'] - 0x2000]]
    if not base:
        c['cost cases: no state!'] += 1
        return c
    pc, R, get, pages, nr = _state_from(base[0])
    st = _load(patch, pages, nr)
    lengths = list(range(0, 1300, 31)) + [5000, 0x7FFF, 0xFFFF]     # not-address: lines of time
    for road in range(95, 330, 26):
        for factor in range(160, 289, 32):
            for total in lengths:
                for reload in (0, 1):
                    st.put('v_mstart', 0, 2)
                    st.put('v_road', road, 2)
                    st.put('v_factor', factor, 2)
                    st.put('v_reload', reload)
                    p = _Patched(get, st, patch.psite)
                    p.clock = [0.0]
                    st.mmu[1] = CODE_PAGE
                    r = [0] * 29
                    r[6], r[7], r[12], r[24] = total >> 8, total & 255, patch.syms['vi_stack'], patch.syms['cost']
                    q = machine(_sim(), p, r, 'cs-p')
                    install(q, st.nextreg)
                    q.set_tracer(_Ports(p.clock, st))
                    p[r[12]], p[r[12] + 1] = 0, 0
                    ok = _run(q, (0,), r[12] + 2, p.clock, st, 100000)
                    st.mmu[1] = 255
                    c['cost cases'] += 1
                    if not ok or not 0 < (q.registers[6] << 8 | q.registers[7]) < TIME_MOST:
                        c['a wait that never ends!'] += 1
    return c


def pause_case(patch, z80):
    """The whole build with the keys the recording never uses: driving, the pause key, a key, driving again, the key that
    leaves the stage. The game must go on after the pause at its pace and come back from the stage."""
    import tempfile
    from . import pacerun
    from . import z80tonex as zt
    c = collections.Counter()
    keys = pacerun.schedule('40-44:1; 75-79:1; 110-114:SPACE; 145-149:SPACE; 180-184:SPACE; 185-430:Q; 431-444:I; 560-567:SPACE; '
                            '568-700:Q; 701-715:U', [], 0)
    with tempfile.TemporaryDirectory() as tmp:
        nex = os.path.join(tmp, 'pause.nex')
        zt.convert(str(z80), nex, None, True, quiet=True, patch=patch)
        sim, st = pacerun.converted_sim(nex, pacerun.snapshot_of(z80).pc)
    pas, left = S('local.loop.copy') + 3, S('local.stage.end.training')     # (key 1 in the menu: a training stage)
    seen = {}

    def frame(f, counts):
        seen[f] = counts.get(pas, 0), counts.get(left, 0)
    pacerun.run(sim, 760, watch=(pas, left), keys=keys, st=st, on_frame=frame)
    held, after = seen[559][0] - seen[450][0], seen[700][0] - seen[580][0]
    c['pause: passes in the pause'], c['pause: passes in 120 frames after it'] = held, after
    if held > 1:
        c['pause: the pause key did not pause!'] += 1
    if not 8 <= after <= 26:                        # passes of 5 to 14 frames
        c['pause: the game does not go on at its pace!'] += 1
    if not seen[759][1]:
        c['pause: the stage was not left!'] += 1
    return c


def wait_cases(patch, states):
    """The loop's own wait for a key (the pause, after the last pass) with the same keys at the same readings: registers with
    R, memory and speed as the original's, the engine on and off."""
    from .simpool import machine
    from .z80n import install

    class Keys(_Ports):
        def __init__(self, held, clock=None, st=None):
            _Ports.__init__(self, clock, st)
            self.held, self.n = held, 0

        def read_port(self, regs, port):
            if port & 0xFF == 0xFE:
                self.n += 1
                return 0xBE if any(a <= self.n < b for a, b in self.held) else 0xBF
            return 0 if port & 0xFF == 0x1F else _Ports.read_port(self, regs, port)

    c = collections.Counter()
    pc = S('local.loop.pause')
    for on in (0, 1):
        base = [s for s in states if SITE[s[0]] == 'local.loop.copy' and s[3][CODE_PAGE][patch.syms['v_active'] - 0x2000] == on]
        for held in ([(0, 9), (33, 99)], [(17, 99)]):
            if not base:
                c['key wait cases: no state!'] += 1
                break
            _, R, mem, pages, nr = base[0]
            get, st = mem.__getitem__, _load(patch, pages, dict(nr))
            R = list(R)
            R[24], R[1], R[26] = pc, R[1] | 0x40, 1             # Z: the pause key is held
            stop, sp = get(R[12]) | get(R[12] + 1) << 8, R[12] + 2
            o, p = _Orig(get), _Patched(get, st, patch.psite)
            so = machine(_sim(), o, list(R), 'cs-o')
            so.set_tracer(Keys(held))
            p.clock = [0.0]
            q = machine(_sim(), p, list(R), 'cs-p')
            install(q, st.nextreg)
            q.set_tracer(Keys(held, p.clock, st))
            ok = _run(so, (stop,), sp, [0.0]) and _run(q, (stop,), sp, p.clock, st)
            c['key wait cases'] += 1
            if not ok or any(so.registers[k] != q.registers[k] for k in CMP) or st.mmu != st.home or not q.registers[26]:
                c['a key wait changed the game!'] += 1
                c['  registers %s' % [(k, so.registers[k], q.registers[k]) for k in CMP if so.registers[k] != q.registers[k]]] += 1
            if any(o.ov.get(a, get(a)) != p.ov.get(a, get(a)) for a in set(o.ov) | set(p.ov) if not R[12] - DEAD <= a < sp):
                c['a key wait changed memory!'] += 1
    return c


class _Player:
    """The original (48K, with its contention) or the build, played frame by frame with chosen keys; states can be kept."""
    WATCH = ('local.loop.top', 'local.loop.copied', 'local.stage.left', 'local.loop.resumed', 'local.first.view', 'local.menu.keys')

    def __init__(self, z80, nex=None):
        from skoolkit.cmiosimulator import CMIOSimulator
        from skoolkit.simutils import from_snapshot
        from . import pacerun
        self.watch = {S(n): n for n in self.WATCH}
        self.frame_t = T_LINE * NLINES
        self.cyc, self.f = 0, 0
        snap = pacerun.snapshot_of(z80)
        if nex is None:
            self.sim = from_snapshot(CMIOSimulator, snap, config={'frame_duration': self.frame_t, 'int_active': 32})
            self.st, self.own, self.mult = None, lambda pc: True, (8,) * 4
            self.sim.registers[25] = 0
        else:
            self.sim, self.st = pacerun.converted_sim(nex, snap.pc)
            self.own, self.mult = pacerun.game_page(self.st), pacerun.MULT
        self.ports = pacerun.Ports(self.sim.tracer if self.st else None, [], lambda: self.cyc // 8 % self.frame_t, self.st)
        self.sim.set_tracer(self.ports)

    def keep(self):
        st = self.st
        mem = {k: bytes(v) for k, v in st['pages'].items()} if st else list(self.sim.memory)
        return mem, st and (list(st['mmu']), dict(st['nr']), st.get('sel')), list(self.sim.registers), self.cyc

    def back(self, kept):
        mem, st, regs, self.cyc = kept
        if self.st:
            for k, v in mem.items():
                self.st['pages'][k][:] = v
            self.st['mmu'][:] = st[0]
            self.st['nr'].clear()
            self.st['nr'].update(st[1])
            self.st['sel'] = st[2]
        else:
            self.sim.memory[:] = mem
        self.sim.registers[:] = regs

    def frame(self, keys):
        """One frame with these keys held -> [(name, time in frames)] of the watched places the game passed."""
        self.ports.hold(keys)
        R, m, ops, watch, own, mult = self.sim.registers, self.sim.memory, self.sim.opcodes, self.watch, self.own, self.mult
        nr = self.st['nr'] if self.st else {}
        size, hits = self.frame_t * 8, []
        end = (self.cyc // size + 1) * size
        if self.st:
            self.st['nrlog'].clear()
        while self.cyc < end:
            pc = R[24]
            if pc in watch and own(pc):
                hits.append((watch[pc], self.cyc / size))
            t = R[25]
            ops[m[pc]]()
            self.cyc += (R[25] - t) * mult[nr.get(7, 0) & 3]
        if R[26] and (self.st or self.cyc - end < 32 * 8):
            t = R[25]
            self.sim.accept_interrupt(R, m, R[24])
            self.cyc += (R[25] - t if not self.st else 19) * 8
        return hits

    def drive(self, passes):
        """From the menu into a stage, Q held, until the drive loop has made that many passes -> the watched places."""
        from .simrun import held_at, parse_keys
        sched, n, hits = parse_keys(PLAY_KEYS), 0, []
        while n < passes:
            got = self.frame(sorted(held_at(sched, self.f)))
            hits += got
            n += sum(w == 'local.loop.copied' for w, _ in got)
            self.f += 1
        return hits


PLAY_KEYS = '40-44:1; 75-79:1; 110-114:SPACE; 145-149:SPACE; 180-184:SPACE; 185-:Q'


def key_cases(patch, z80, taps=None, keys=None, npass=12):
    """The keys are read as long after the last reading as in the original (48K, with contention), wherever the build made
    something shorter: a stage's first passes, driving, after a pause, leaving a stage, the menu after it. And every key tapped
    for 2 to 25 frames after a pause does what it does in the original: drives on, pauses again, leaves the stage."""
    import tempfile
    from . import z80tonex as zt
    c, seen = collections.Counter(), {}
    taps = taps or {'I': range(2, 26), **{k: (2, 8, 25) for k in ('Q', 'A', 'O', 'P', 'U', 'SPACE', 'ENTER')}}
    with tempfile.TemporaryDirectory() as tmp:
        nex = os.path.join(tmp, 'keys.nex')
        zt.convert(str(z80), nex, None, True, quiet=True, patch=patch)
        for who, m in (('original', _Player(z80)), ('build', _Player(z80, nex))):
            ev = m.drive(npass)
            first = [t for w, t in ev if w == 'local.first.view'][-1]
            polls = [t for w, t in ev if w == 'local.loop.top' and t > first]
            times = {'the stage\'s first pass %d' % (i + 1): polls[i + 1] - polls[i] for i in range(4)}
            for _ in range(16):
                m.frame(['I'])
            for _ in range(30):
                m.frame([])
            kept = m.keep()
            what = {}
            for key, lens in taps.items():
                for n in lens:
                    m.back(kept)
                    ev = []
                    for i in range(n + 26):
                        ev += m.frame([key] if i < n else [])
                    passes = sum(w == 'local.loop.copied' for w, _ in ev)
                    what[key, n] = 'left' if any(w == 'local.stage.left' for w, _ in ev) else 'drives' if passes >= 2 else 'paused'
                    if (key, n) == ('SPACE', 8):
                        t0 = next(t for w, t in ev if w == 'local.loop.resumed')
                        p = [t for w, t in ev if w == 'local.loop.top' and t > t0]
                        times['after a pause'], times['the pass after that'] = p[0] - t0, p[1] - p[0]
            m.back(kept)
            ev = []
            for i in range(70):
                ev += m.frame(['U'] if i < 8 else [])
            t0 = next((t for w, t in ev if w == 'local.stage.left'), None)
            if t0 is not None:
                times['from leaving a stage to the menu\'s keys'] = next((t for w, t in ev if w == 'local.menu.keys' and t > t0), 99) - t0
            seen[who] = times, what
    (to, wo), (tb, wb) = seen['original'], seen['build']
    for k, v in to.items():
        c['keys: hundredths of a frame, original, ' + k] = round(100 * v)
        c['keys: hundredths of a frame, build, ' + k] = round(100 * tb.get(k, 0))
        if not -0.6 <= tb.get(k, 0) - v <= 0.6:
            c['keys read at another time: %s!' % k] += 1
    for key in taps:
        d = [n for n in taps[key] if wo[key, n] != wb[key, n]]
        c['keys: tap lengths tried'] += len(taps[key])
        c['keys: tap lengths that end otherwise'] += len(d)
        if len(d) > 1:                              # one length at the limit may fall on either side of a reading
            c['a tapped key does something else: %s at %s!' % (key, d[:5])] += 1
    c['keys: longest tap of the pause key that drives on, original'] = max([n for n in taps.get('I', ()) if wo['I', n] == 'drives'] or [0])
    c['keys: longest tap of the pause key that drives on, build'] = max([n for n in taps.get('I', ()) if wb['I', n] == 'drives'] or [0])
    return c


def unit_tests(patch, states, z80=None):
    """The cases the recording does not reach; with the snapshot, the whole build played too."""
    c = view_cases(patch, states) + beam_cases(patch, states) + stop_cases(patch, states) + cost_cases(patch, states) \
        + wait_cases(patch, states)
    if z80:
        c.update(play_case(patch, z80))
        c.update(pause_case(patch, z80))
        c.update(key_cases(patch, z80))
    return c


def _screen(m, R):
    return bytes(m[row_addr(y) + i] for y in range(VIEW_H) for i in range(24))


NEGATIVES = {   # name: (symbol, new bytes, the check that must catch it)
    'no wait for the original\'s time': ('commit.neg_wait', b'\0\0', 'play'),
    'a copy never waits for the beam': ('off_beam', b'\xC9', 'beam'),
    'a figure\'s mask is not applied': ('plot_units', None, 'views'),
    'the last step is no step': ('view.neg_full', b'\xAF', 'views'),
    'R is not given back': ('commit.neg_r', b'\x3E\0', 'replay'),
}


def negative_patches(on=True):
    out = []
    for nm, (sym, new, _check) in NEGATIVES.items():
        q = Patch()
        a = q.syms[sym] - 0x2000
        if new is None:                             # AND E of every unrolled plot unit -> AND A
            for k in range(9):
                assert q.ram[a + 2 + 6 * k] == 0xA3
                q.ram[a + 2 + 6 * k] = 0xA7
        else:
            q.ram[a:a + len(new)] = new
        q.extra_banks[CODE_PAGE // 2] = bytes(q.ram) + bytes(q.page)
        out.append((nm, q))
    return out


def auto(a, z80, name, out, say):
    import hashlib
    import json
    from . import nextboot
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : carlos_sainz (no colour clash, no sprites: the road drawn again every frame, the game at its own pace)')
    path = lambda s: os.path.join(str(out), name + s)
    ok, made = True, {}
    for label, suffix, patch in (('Plain', '.nex', None), ('Smooth', '_sprites.nex', Patch()),
                                 ('Original', '_original.nex', Patch(on=False))):
        zt.convert(str(z80), path(suffix), None, True, quiet=True, patch=patch)
        _pc, t0, tn = nextboot.tail_of(path(suffix))
        bad = nextboot.check(path(suffix), str(z80), patch, tail=(t0, t0 + tn)) if patch else \
            nextboot.check(path(suffix), str(z80), tail=(t0, t0 + tn))
        say('%-10s: %s  %s  boot %s' % (label, name + suffix, md5(path(suffix)), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        ok, made[suffix] = ok and not bad, patch
    b0, b1 = open(path('_sprites.nex'), 'rb').read(), open(path('_original.nex'), 'rb').read()
    nd = sum(1 for x, y in zip(b0, b1) if x != y) if len(b0) == len(b1) else -1
    say('Toggle    : "%s" off = %s: %s' % (ON_TOGGLE, name + '_original.nex',
                                          'one byte (the option byte)' if nd == 1 else 'NOT one byte from the base (%d)' % nd))
    ok = ok and nd == 1
    with open(path('_outputs.json'), 'w') as f:
        json.dump(dict(default=name + '_sprites.nex', plain=name + '.nex', colours={}, other=[],
                       toggles={ON_TOGGLE: dict(logic=False, what=ON_WHAT, default=name + '_original.nex', loading=None,
                                                colours={})}), f, indent=1)
    patch = made['_sprites.nex']
    neg = {}
    for r in list(a.rzx or []):
        quick = max(a.quick, MIN_FRAMES) if getattr(a, 'quick', None) else None
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        u = unit_tests(patch, states, z80)
        off = verify(made['_original.nex'], r, stop=MIN_FRAMES)[0]
        fails = {k: v for k, v in list(c.items()) + list(u.items()) if k.endswith('!')}
        fails.update({ON_TOGGLE + ' off: ' + k: v for k, v in off.items() if k.endswith('!')})
        if not c['views compared'] or not c['passes']:
            fails['no view shown: nothing verified'] = 1
        visiblecheck.report(runchecks.RUN, 'the 24 x 16 colour cells of the road window at every copy: the build writes '
                            'none, the memory compare at every hook covers all 768', 384 * c['passes'], 0, 0,
                            'the original has no clash: the window has one ink on black in every cell, figures included')
        for nm, q in negative_patches():
            how = {'views': lambda: view_cases(_prep(q), states, 40), 'beam': lambda: beam_cases(_prep(q), states),
                   'replay': lambda: verify(q, r, stop=1600)[0], 'play': lambda: play_case(q, z80, 700)}[NEGATIVES[nm][2]]
            bad = [k for k in how() if k.endswith('!') and 'no state' not in k]
            neg[nm] = bool(bad)
        say('Units     : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d views compared pixel by pixel, %d last views equal to the original\'s '
            'own buffer -> %s' % (os.path.basename(str(r)), c['frames'], c['passes'], c['views compared'],
                                  c['pass views equal to the original\'s buffer'],
                                  'IDENTICAL' if not fails else 'FAILED %s' % str(fails)[:600]))
        for k in sorted(c):
            if not k.endswith('!') and k != 'frames':
                say('            %s: %s' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    if neg:
        runchecks.negatives(runchecks.RUN, neg)
        missed = sorted(nm for nm, v in neg.items() if not v)
        say('Negatives : %d of %d caught%s' % (len(neg) - len(missed), len(neg), '; not caught: %s' % ', '.join(missed) if missed else ''))
        ok = ok and not missed
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
