"""Mercenary: Escape from Targ (Novagen, 1987, 48K) - engine 'mercenary': the wireframe lines in colour on a Layer 2
overlay over the game's own view. Facts and decisions: games/mercenary.md; hooks: asm/mercenary_hooks.asm.

The game draws every line of its 208 x 112 view into a 1-bit back buffer with one of eight quadrant routines (entered
by PUSH DE / RET from its dispatcher) and copies the buffer to the screen once a pass. Nothing the game does changes:
the ULA keeps its horizon and its own lines. Each quadrant routine's entry plots the same pixels into the back Layer 2
buffer in the line colour; the copy swaps the Layer 2 buffers, both off the video beam (a frame shows one whole view); the view clear removes the back buffer's lines; the
main loop hides Layer 2 while a lift moves, the clear when the game is about to fill the view (a crash). The verify runs every quadrant routine on the original and takes the
pixels it stepped through (every byte it writes, with the mask in E) as the truth for the Layer 2 pixels.
"""
import collections
import copy
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck

T = sitetable.load('mercenary')
S = T.site
CODE_PAGE, ROM_PAGE = 24, 25
L2_BANK0, L2_BANK1 = 16, 19
QUADS = [S('local.line.q%d' % n) for n in range(1, 9)]
COPY, CLEAR, MAIN = S('local.copy'), S('local.clear'), S('local.main.loop')
MAIN_FIRST = S('local.main.first')
BUF_TOP = S('local.buffer.top')
BUF_LO = BUF_TOP - 26 * 111
V_UG, V_ROOM, V_LIFT, V_EFFECT, V_MODE = (S('local.var.underground'), S('local.var.room.colour'),
                                          S('local.var.lift'), S('local.var.effect'), S('local.var.draw.mode'))
# the copy and the clear are hooked at their second instruction (one instruction a site: an interrupt can never
# return into a site's bytes); their first (LD A,14 / LD A,2) runs as before
COPY, CLEAR = COPY + 2, CLEAR + 2
SITES = {   # addr: (original, new opcode, hook symbol, kind)
    COPY: ('21e6b3', 0xC3, 'h_copy', 'copy'),
    CLEAR: ('3272cc', 0xC3, 'h_clr', 'clear'),
    MAIN: ('cd2af7', 0xCD, 'h_main', 'main'),
}
for _n, _a in enumerate(QUADS):
    SITES[_a] = (T.expected('local.line.q%d' % (_n + 1))[:3].hex(), 0xC3, 'h_q%d' % (_n + 1), 'line')
INTERIORS = {a + k: a for a, s in SITES.items() for k in range(1, len(s[0]) // 2)}
CMP = list(hooklib.CMP_R)          # every register, R included: the game takes random numbers from R
RAM = hwaddr.BANK_SIZE
FAST = 6.5                         # 28 MHz's real factor with the read wait states (hooklib.NextModel)
FRAME_T = 69888                    # not-address: T a 48K frame
T_LINE, NLINES = 224, 312
MIN_FRAMES = 3500                  # the recording's first view pass is at frame 2651 (the start menu before it): any
                                   # shorter window would verify nothing, so every replay here runs at least this far
DEAD = 64                          # stack bytes below SP a hook may leave different (its own calls and pushes)
VIEW_X, VIEW_Y, VIEW_W, VIEW_H = 24, 16, 208, 112
NO_SPRITES = True                  # the lines go to Layer 2, no figure is a sprite: only the scenery map is asked
scenery_map = scenerypaint.ula_map      # the view is lines and a filled horizon, no tile map: the 768 colour cells
ATTR_VIEW = hwaddr.ATTR + 2 * 32 + 3            # the view's top-left colour cell (row 2, column 3)
TRANS = 0xE3
COL_DOT, COL_SOLID, MODE_DOT = 0x6D, 0xB6, 0x05
SPEC = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
COLOUR_NOTE = ('outdoors grey 0x6D (dotted lines) and dark white 0xB6 (solid lines); underground the room\'s PAPER '
               '(bright magenta as 0xE7, never the transparent 0xE3)')
ON_TOGGLE = 'Coloured lines'
ON_WHAT = 'the lines in colour on Layer 2 (off: the original look, Layer 2 never shown)'
FAST_TOGGLE = 'Full speed'
FAST_WHAT = 'no pace window: the view copy at 28 MHz with no wait (off: the original pace)'


def is_mercenary(snap):
    return T.accepts(snap)


def load_profile():
    return enginekit.load_profile('mercenary')


def colour(get):
    """The line colour the hook plots, from the game's state."""
    if get(V_UG):
        a = get(V_ROOM)
        return SPEC[(a >> 3) & 15]
    return COL_DOT if get(V_MODE) == MODE_DOT else COL_SOLID


class Patch:
    name = 'Mercenary: the lines in colour on Layer 2'
    uses_printer_buffer = False
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, on=True, fast=False):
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
        self.ram[self.syms['v_fast'] - 0x2000] = 1 if fast else 0
        self.on, self.fast = on, fast
        self.page = bytearray(rom[0x2000:RAM])
        self.page[lo - 0x2000:hi - 0x2000] = self.ven
        self.extra_banks = {CODE_PAGE // 2: bytes(self.ram) + bytes(self.page)}
        self.sites = [(a, bytes.fromhex(s[0]), bytes((s[1],)) + self.syms[s[2]].to_bytes(2, 'little'))
                      for a, s in SITES.items()]
        if not on:
            self.name = 'Mercenary: the original look (Layer 2 never shown)'

    def apply(self, snap):
        if not is_mercenary(snap):
            raise ValueError('Not the supported Mercenary snapshot')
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
    zt.convert(str(source), str(destination), patch=p, quiet=True, keep_printer_buffer=True)
    return p


# ---- the machine a hook runs on ------------------------------------------------------------------------------------
class State:
    """What persists between hooks: the code page, the Next's registers, the Layer 2 pages, port 0x123B."""
    def __init__(self, patch):
        self.code = bytearray(patch.ram)
        self.nr = {7: 0, 0x50: 255, 0x51: 255, 0x12: L2_BANK0}
        self.l2 = {}
        for b in (L2_BANK0, L2_BANK1):
            for k in range(6):
                self.l2[b * 2 + k] = bytearray([TRANS] * 8192 if k < 4 else 8192)
        self.show = 0
        self.sel = 0
        self.ports = []
        self.writes = []
        self.real = 0.0
        self.t0 = 0

    def nextreg(self, reg, val):
        self.nr[reg] = val

    def port(self, port, val):
        if port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        elif port == hwaddr.PORT_LAYER2:
            self.show = val
        elif port != hwaddr.PORT_NEXT_REG_DATA:
            self.ports.append((port & 0xFF, val))

    def v(self, sym, patch):
        return self.code[patch.syms[sym] - 0x2000]

    def buffer(self, bank):
        """{(x, y): colour} of the view region of the Layer 2 buffer at that bank, transparent left out."""
        out = {}
        for y in range(VIEW_Y, VIEW_Y + VIEW_H):
            pg = self.l2[bank * 2 + (y >> 5)]
            base = (y & 31) * 256
            row = pg[base + VIEW_X:base + VIEW_X + VIEW_W]
            if row.count(TRANS) == VIEW_W:
                continue
            for k, c in enumerate(row):
                if c != TRANS:
                    out[(VIEW_X + k, y)] = c
        return out


class _Ov:
    """64K view of the live memory; writes stay in ov. wr: (address, value, E) of every write, when asked."""
    def __init__(self, get, regs=None):
        self.get, self.ov, self.regs, self.wr = get, {}, regs, None

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
            if self.wr is not None:
                self.wr.append((a, v, self.regs[5]))

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: the alt ROM (or the code page at slot 1, a Layer 2 page at slot 0, as the MMU maps them),
    the site bytes patched."""
    def __init__(self, get, patch, st):
        _Ov.__init__(self, get)
        self.patch, self.st, self.romw = patch, st, 0
        self.psite, self.rom = patch.psite, patch.rom0

    def __getitem__(self, a):
        if a < RAM:
            if a >= 0x2000:
                return self.st.code[a - 0x2000] if self.st.nr.get(0x51, 255) == CODE_PAGE else self.patch.page[a - 0x2000]
            pg = self.st.nr.get(0x50, 255)
            if pg != 255:
                return self.st.l2[pg][a] if pg in self.st.l2 else 0
            return self.rom[a]
        v = self.psite.get(a)
        return _Ov.__getitem__(self, a) if v is None else v

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
            return
        if a >= 0x2000:
            if self.st.nr.get(0x51, 255) == CODE_PAGE:
                self.st.code[a - 0x2000] = v
            else:
                self.romw += 1
            return
        pg = self.st.nr.get(0x50, 255)
        if pg in self.st.l2:
            self.st.l2[pg][a] = v
            self.st.writes.append((pg, a, v))
        else:
            self.romw += 1


class _Ports:
    def __init__(self, st=None):
        self.st, self.ports = st, []

    def read_port(self, regs, port):
        if self.st is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            if self.st.sel in (0x1E, 0x1F):     # the video line from the run's T count
                line = regs[25] // T_LINE % NLINES
                return line >> 8 & 1 if self.st.sel == 0x1E else line & 0xFF
            return self.st.nr.get(self.st.sel, 0) & (3 if self.st.sel == 7 else 0xFF)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.st is not None:
            self.st.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _rw():
    from .sk import rw_simulator
    return rw_simulator()


def _run(sim, stop, stop_sp, limit=4000000, st=None):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    real = 0.0
    while n == 0 or R[24] != stop or R[12] != stop_sp:
        t = R[25]
        fast = st is not None and st.nr.get(7, 0) == 3
        ops[mem[R[24]]]()
        real += (R[25] - t) / FAST if fast else R[25] - t
        n += 1
        if n > limit:
            return False
    if st is not None:
        st.real = real
    return True


def _stop(pc, get, R):
    """Where the site's work ends: a quadrant routine and the copy at their RET, the clear after its 5 bytes, the
    main loop's call at the called routine."""
    kind = SITES[pc][3]
    if kind in ('line', 'copy'):
        return get(R[12]) | get(R[12] + 1) << 8, R[12] + 2
    if kind == 'clear':
        return CLEAR + 3, R[12]
    return MAIN_FIRST, R[12] - 2


def l2_pixels(writes, bank):
    """Layer 2 writes -> {(x, y): colour} for the buffer at that bank (later writes win)."""
    out = {}
    for pg, a, v in writes:
        k = pg - bank * 2
        if 0 <= k < 6:
            out[(a & 255, k * 32 + (a >> 8))] = v
    return out


def truth_pixels(get, wr):
    """The pixels a quadrant routine stepped through: each byte it wrote in the back buffer, the pixel the mask in E
    (its one clear bit) names -> [(x, y)] in the view."""
    out = []
    for a, v, e in wr:
        y = (BUF_TOP + 25 - a) // 26
        col = a - (BUF_TOP - 26 * y)
        if not BUF_LO <= a <= BUF_TOP + 25:
            continue                            # the routine's own stack (its CALL of the set-up)
        if not (0 <= y < VIEW_H and 0 <= col < 26):
            out.append(None)
            continue
        m = ~e & 0xFF
        if m == 0 or m & (m - 1):
            out.append(None)
            continue
        out.append((col * 8 + 7 - (m.bit_length() - 1), y))
    return out


def event(patch, pc, get, R, st):
    """The original's and the patched code from this state to the site's end. -> (failures, the original's overlay,
    the original's back buffer writes, hook real T at 3.5 MHz minus the original's)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop, stop_sp = _stop(pc, get, R)
    fl = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'mer-o')
    o.regs, o.wr = so.registers, []
    po = _Ports()
    so.set_tracer(po)
    if not _run(so, stop, stop_sp):
        fl.append('original did not reach the end of the site')
    p = _OvP(get, patch, st)
    sp = machine(Sim, p, list(R), 'mer-p')
    install(sp, st.nextreg)
    sp.set_tracer(_Ports(st))
    n0 = len(st.ports)
    del st.writes[:]
    speed = st.nr.get(7, 0)
    try:
        reached = _run(sp, stop, stop_sp, st=st)
    except Exception as x:                     # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]], o, o.wr, 0
    if not reached:
        return fl + ['hook did not reach the end of the site'], o, o.wr, 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %04X, patched %04X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if st.nr.get(7, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, st.nr.get(7, 0)))
    if st.nr.get(0x50, 255) != 255 or st.nr.get(0x51, 255) != 255:
        fl.append('MMU not restored')
    if po.ports != st.ports[n0:]:
        fl.append('port writes differ %s %s' % (po.ports[:3], st.ports[n0:][:3]))
    del st.ports[n0:]
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        if top - DEAD <= a < top:
            continue
        vo, vp = o.ov.get(a, get(a)), p.ov.get(a, get(a))
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    st.t_orig = so.registers[25] - R[25]
    st.last_p = p
    return fl, o, o.wr, st.real - st.t_orig


def _prep(patch):
    from .build import rom48
    patch.rom0 = bytes(rom48())
    patch.psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    return patch


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the recording. At every site: the patched code against the original's (registers incl. R, all RAM but
    dead stack, clock, MMU, ports, ROM writes). At every line: the Layer 2 pixels the hook wrote against the pixels the
    original's routine stepped through, in the line colour. After every clear: the back Layer 2 buffer holds no line;
    after every copy: the shown buffer holds exactly the pass's lines, Layer 2 shown unless the lift moves.
    -> (Counter, examples[, states])."""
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
            h.debt = 0.0
            h.fc = collections.Counter()
            h.reset()

        def reset(h):
            h.st = State(patch)
            h.want = {L2_BANK0: {}, L2_BANK1: {}}

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            h.reset()
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            for k, v in h.fc.items():          # calls a frame, the worst frame
                if v > c['calls a frame worst, ' + k]:
                    c['calls a frame worst, ' + k] = v
            h.fc = collections.Counter()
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

        def back(h):
            return L2_BANK1 if h.st.v('v_back', patch) else L2_BANK0

        def before(h, pc):
            if pc in INTERIORS:
                cnt[pc] += 1
                return
            if pc not in SITES:
                return
            kind = SITES[pc][3]
            c[kind] += 1
            h.fc[kind] += 1
            R = list(h.R)
            if kind == 'clear' and h.st.code[patch.syms['v_ovf1' if h.st.v('v_back', patch) else 'v_ovf0'] - 0x2000]:
                c['clear: full Layer 2 clears (note list full)'] += 1
            if collect and sum(1 for x in states if x[0] == pc) < collect and c[kind] % 11 == 1:
                states.append((pc, R, bytes(h.get(a) for a in range(65536)), bytes(h.st.code)))
            back = h.back()
            col = colour(h.get)
            fl, o, wr, t = event(patch, pc, h.get, R, h.st)
            c['real T the hooks add (3.5 MHz), ' + kind] += t
            c['original T, ' + kind] += getattr(h.st, 't_orig', 0)
            if kind == 'copy':                  # the window pads to the original's time; the debt is repaid from it
                pay = min(h.debt, max(0.0, -t))
                h.debt -= pay
                c['pace: repaid T'] += pay
            else:
                h.debt += t
                c['pace: debt T'] += t
            for k in fl:
                h.fail('%s: %s' % (kind, k.split(':')[0] if k.startswith(('memory', 'register')) else k), (k,))
            if fl:
                h.resync()
                return
            if kind == 'line':
                h.line(pc, o, wr, col, back)
            elif kind == 'clear':
                h.want[back] = {}
                left = h.st.buffer(back)
                c['clear checks'] += 1
                if left:
                    h.fail('back Layer 2 buffer not clear after the clear', (len(left), sorted(left.items())[:3]))
                    h.resync()
                if h.get(V_EFFECT) == 1 and not h.get(V_UG):
                    c['clear: Layer 2 hidden for the game\'s fill'] += 1
                    if h.st.show:
                        h.fail('Layer 2 shown over the game\'s fill of the view', ())
            elif kind == 'copy':
                shown = h.st.nr.get(0x12)
                c['layer checks'] += 1
                if shown != back:
                    h.fail('the buffer drawn is not the one shown', (shown, back))
                    h.resync()
                    return
                got = h.st.buffer(shown)
                want = h.want[back]
                bad = [q for q in set(got) | set(want) if got.get(q) != want.get(q)]
                if bad:
                    h.fail('shown Layer 2 differs from the pass\'s lines', (len(bad), [(q, got.get(q), want.get(q)) for q in sorted(bad)[:3]]))
                    h.resync()
                c['layer pixels compared'] += len(want)
                # the view's colour cells after the copy: the original's and the build's (the event's memory compare
                # covers them; counted here for the visible-colour report)
                c['visible: cells checked'] += 14 * 26
                c['visible: cells with a line colour (build)'] += sum(
                    1 for r in range(14) for k in range(26)
                    if o[ATTR_VIEW + 32 * r + k] != h.st.last_p[ATTR_VIEW + 32 * r + k])
                vis = 2 if patch.on and not h.get(V_LIFT) else 0
                if h.st.show != vis:
                    h.fail('Layer 2 shown state wrong after the copy', (h.st.show, vis))
                c['copies with Layer 2 shown'] += 1 if h.st.show else 0
            elif kind == 'main':
                if h.get(V_LIFT) and h.st.show:
                    h.fail('Layer 2 shown while the lift moves', (h.get(V_LIFT),))
                c['main: lift'] += 1 if h.get(V_LIFT) else 0

        def line(h, pc, o, wr, col, back):
            px = truth_pixels(h.get, wr)
            if None in px:
                h.fail('line write outside the back buffer or not one pixel', (hex(pc), len(px)))
                px = [q for q in px if q is not None]
            want = {(VIEW_X + x, VIEW_Y + y): col for x, y in px} if patch.on else {}
            got = l2_pixels(h.st.writes, back)
            other = [w for w in h.st.writes if not 0 <= w[0] - back * 2 < 6]
            if other:
                h.fail('line written to the shown buffer', (hex(pc), other[:2]))
            if got != want:
                bad = sorted(set(got) ^ set(want)) or sorted(q for q in got if got[q] != want.get(q))
                h.fail('line pixels differ (q%d)' % (QUADS.index(pc) + 1),
                       (len(got), len(want), bad[:4], [got.get(q) for q in bad[:2]], [want.get(q) for q in bad[:2]]))
                h.resync()
                return
            h.want[back].update(want)
            c['line pixels compared'] += len(want)
            c['lines, q%d' % (QUADS.index(pc) + 1)] += 1
            c['line colour %02X' % col] += 1
            c['line: no pixel'] += 0 if want or not patch.on else 1

        def resync(h):
            """After a reported difference: on from a fresh state, so one fault is not counted at every later check."""
            st = State(patch)
            st.nr = dict(h.st.nr)
            st.code[:] = h.st.code
            for k, v in h.st.l2.items():
                st.l2[k][:] = v
            h.st = st
            for b in h.want:
                h.want[b] = st.buffer(b)

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    c['pace: debt left T'] = int(h.debt)
    tot = FRAME_T * max(1, c['frames'])
    ex['pace: real time the hooks add, % of the recording (model at 6.5 x for 28 MHz)'] = [
        round(100.0 * max(0.0, h.debt) / tot, 3)]
    for a, site in INTERIORS.items():
        if cnt[a]:
            c['jump into a patched instruction (%04X)!' % a] += 1
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- the pace window, under the Next model ----------------------------------------------------------------------------
class _OvN(_OvP):
    def __init__(self, get, patch, st, nr):
        _OvP.__init__(self, get, patch, st)
        self.st.nr = nr


def window_time(patch, R, mem, code, fast=FAST, limit=6000000):
    """The copy (its site to its RET) on the original at 3.5 MHz and on the build under hooklib.NextModel (the copy at
    28 MHz, the swap, the wait on the modelled video line). -> (original T, build real T at 3.5 MHz), or None."""
    from .simpool import machine
    _prep(patch)
    R = list(R)
    R[24] = COPY
    stop, sp0 = mem[R[12]] | mem[R[12] + 1] << 8, R[12] + 2
    so = machine(_rw(), _Ov(mem.__getitem__), list(R), 'mer-wo')
    so.set_tracer(_Ports())
    if not _run(so, stop, sp0, limit):
        return None
    t_o = so.registers[25] - R[25]
    st = State(patch)
    st.code[:] = code
    st.code[:patch.syms['code_end'] - 0x2000] = patch.ram[:patch.syms['code_end'] - 0x2000]
    st.code[patch.syms['v_pace'] - 0x2000:patch.syms['v_pace'] - 0x2000 + 26] = bytes(26)
    for s in ('v_on', 'v_fast'):
        st.code[patch.syms[s] - 0x2000] = patch.ram[patch.syms[s] - 0x2000]
    m = _OvP(mem.__getitem__, patch, st)
    sp = machine(_rw(), m, list(R), 'mer-wp')
    nm = hooklib.NextModel(sp, speed=0, fast=fast)
    st.nr = nm.nr
    st.nr.update({0x50: 255, 0x51: 255})
    t0 = nm.now()
    n = 0
    while n == 0 or sp.registers[24] != stop or sp.registers[12] != sp0:
        sp.opcodes[m[sp.registers[24]]]()
        n += 1
        if n > limit:
            return None
    return t_o, nm.now() - t0


def window_cases(patch, states):
    c = collections.Counter()
    for pc, R, mem, code in states:
        if pc != COPY:
            continue
        for fast in (FAST, 8.0):
            r = window_time(patch, R, mem, code, fast)
            if r is None:
                c['pace window did not end!'] += 1
                continue
            t_o, t_b = r
            c['pace window cases'] += 1
            ratio = t_b / float(t_o)
            c['pace window build/original x1000 (worst)'] = max(c['pace window build/original x1000 (worst)'], int(ratio * 1000))
            if patch.fast:
                continue
            k = hooklib.pace_check(t_o, t_b)
            if k:
                c['pace window at %.1f x: %s' % (fast, k)] += 1
    return c


# ---- a change of view against the video beam ---------------------------------------------------------------------------
# The view is on two layers: the ULA's copy (many lines of the beam long) and the Layer 2 swap (one register). A frame that
# shows part of either change shows old and new lines together, and the original's own lines beside the coloured ones: no
# compare of memory, layers or passes can see that, only the time of each write against the row the beam is on.
BEAM_LINES = sorted(set(range(0, NLINES, 12)) | {12, 13, 16, 100, 101, 102, 103, 126, 127, 128})


class _OvB(_OvP):
    """The patched machine, noting when the first and the last byte of each view row on the ULA screen is written."""
    now, rows = None, None

    def __setitem__(self, a, v):
        if self.rows is not None and RAM <= a < hwaddr.ATTR:
            y = (a >> 8 & 7) | (a >> 2 & 0x38) | (a >> 5 & 0xC0)
            if VIEW_Y <= y < VIEW_Y + VIEW_H and VIEW_X // 8 <= (a & 31) < (VIEW_X + VIEW_W) // 8:
                t = self.now()
                self.rows[y] = (self.rows.get(y, (t,))[0], t)
        _OvP.__setitem__(self, a, v)


class _Beam(hooklib.NextModel):
    """NextModel, noting when the Layer 2 buffer (NR 0x12) and its visibility (port 0x123B) change."""
    def __init__(self, *a, **kw):
        self.swaps, self.vis = [], []
        hooklib.NextModel.__init__(self, *a, **kw)

    def nextreg(self, reg, v):
        if reg == 0x12:
            self.swaps.append(self.now())
        hooklib.NextModel.nextreg(self, reg, v)

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_LAYER2:
            self.vis.append(self.now())
        hooklib.NextModel.write_port(self, regs, port, value, *x)


def _beam_run(patch, pc, R, mem, code, line, fast, limit=6000000):
    """One hook entered with the beam at that video line. -> (the memory with its rows, the model, T taken), or None."""
    from .simpool import machine
    _prep(patch)
    R = list(R)
    R[24] = pc
    stop, sp0 = _stop(pc, mem.__getitem__, R)
    st = State(patch)
    st.code[:] = code
    for a, b in ((0, patch.syms['code_end'] - 0x2000), (patch.syms['ven'] - 0x2000, patch.syms['ven_end'] - 0x2000)):
        st.code[a:b] = patch.ram[a:b]
    st.code[patch.syms['v_pace'] - 0x2000:patch.syms['v_pace'] - 0x2000 + 26] = bytes(26)
    for s in ('v_on', 'v_fast'):
        st.code[patch.syms[s] - 0x2000] = patch.ram[patch.syms[s] - 0x2000]
    m = _OvB(mem.__getitem__, patch, st)
    sp = machine(_rw(), m, R, 'mer-beam')
    nm = _Beam(sp, speed=0, fast=fast, line=line)
    st.nr = nm.nr
    st.nr.update({0x50: 255, 0x51: 255})
    m.now, m.rows = nm.now, {}
    t0, n = nm.now(), 0
    while n == 0 or sp.registers[24] != stop or sp.registers[12] != sp0:
        sp.opcodes[m[sp.registers[24]]]()
        n += 1
        if n > limit:
            return None
    return m, nm, nm.now() - t0


def half_frames(rows, swaps, vis, t0, t1):
    """The frames between t0 and t1 that show a half-made change of view. rows: {screen row: (first, last write)}; swaps, vis:
    the times of the Layer 2 changes. A row is new once all of it is written before the beam's line begins, old while the
    line ends before the first write. -> the frame count."""
    bad = 0
    for f in range(int(t0 // (NLINES * T_LINE)), int(t1 // (NLINES * T_LINE)) + 2):
        seen = set()
        for y in range(VIEW_Y, VIEW_Y + VIEW_H):
            a = (f * NLINES + y) * T_LINE
            for ch in ([rows[y]] if y in rows else []) + [(t, t) for t in swaps[-1:] + vis[-1:]]:
                seen.add('new' if ch[1] <= a else 'old' if ch[0] >= a + T_LINE else 'half')
        bad += len(seen) > 1 or 'half' in seen
    return bad


def beam_cases(patch, states):
    """The copy entered with the beam at every part of the frame: every frame shows the whole old or the whole new view, on
    both layers, and the pace window still ends at the original's time; the two hidings of Layer 2 (the lift, the fill of the
    view after a crash) are off the view."""
    c = collections.Counter()
    for pc, R, mem, code in [s for s in states if s[0] == COPY][:1]:
        t_o = window_time(patch, R, mem, code)[0]
        for fast in (FAST, 8.0):
            for line in BEAM_LINES:
                r = _beam_run(patch, COPY, R, mem, code, line, fast)
                if r is None or len(r[0].rows) != VIEW_H or not r[1].swaps:
                    c['beam: the copy or its swap did not happen!'] += 1
                    continue
                m, nm, t_b = r
                c['beam cases, copy'] += 1
                t0 = line * T_LINE
                if half_frames(m.rows, nm.swaps, nm.vis, t0, t0 + t_b):
                    c['beam: a frame shows a half-made change of view!'] += 1
                if not patch.fast and hooklib.pace_check(t_o, t_b):
                    c['beam: pace window off the original\'s time!'] += 1
                if patch.fast:
                    c['beam: worst wait of the full-speed copy, T'] = max(c['beam: worst wait of the full-speed copy, T'], int(t_b))
    for pc, R, mem, code in [s for s in states if s[0] == MAIN][:1] + [s for s in states if s[0] == CLEAR][:1]:
        m2, code2 = bytearray(mem), bytearray(code)
        m2[V_UG], m2[V_EFFECT], m2[V_LIFT] = 0, 1 if pc == CLEAR else 0, 1 if pc == MAIN else 0
        if 'v_vis' in patch.syms:
            code2[patch.syms['v_vis'] - 0x2000] = 2
        for line in BEAM_LINES:
            r = _beam_run(patch, pc, R, bytes(m2), bytes(code2), line, FAST)
            c['beam cases, hiding Layer 2'] += 1
            if r is None or not r[1].vis:
                c['beam: Layer 2 not hidden!'] += 1
            elif half_frames({}, [], r[1].vis, line * T_LINE, line * T_LINE + r[2]):
                c['beam: Layer 2 hidden in the middle of the view!'] += 1
    if not c['beam cases, copy']:
        c['beam: no copy to try!'] += 1
    return c


# ---- cases the recording may not reach, the broken builds ------------------------------------------------------------
def _site_run(patch, pc, R, mem, code, speed):
    _prep(patch)
    st = State(patch)
    st.code[:] = code
    for a, b in ((0, patch.syms['code_end'] - 0x2000), (patch.syms['ven'] - 0x2000, patch.syms['ven_end'] - 0x2000)):
        st.code[a:b] = patch.ram[a:b]           # the hook code is the patch's own (a negative control's), data the state's
    for s in ('v_on', 'v_fast'):
        st.code[patch.syms[s] - 0x2000] = patch.ram[patch.syms[s] - 0x2000]
    st.nr[7] = speed
    R2 = list(R)
    R2[24] = pc
    fl, o, wr, t = event(patch, pc, mem.__getitem__, R2, st)
    return fl, st, wr


def unit_tests(patch, states, neg=True):
    """Every captured site entered at each CPU speed (exit speed, same result); each line case's pixels against the
    original's; the plot from every quadrant at the view's edges (the clip stops)."""
    _prep(patch)
    c = collections.Counter()
    by = collections.defaultdict(list)
    for pc, R, mem, code in states:
        by[pc].append((R, mem, code))
    for pc, lst in by.items():
        R, mem, code = lst[0]

        def run(site, clock):
            fl, st, wr = _site_run(patch, site, R, mem, code, clock)
            for k in fl:
                c['%s at clock %d: %s FAIL!' % (SITES[site][3], clock, k[:60])] += 1
            return st.nr.get(7, 0), (sorted(st.writes), st.show, st.nr.get(0x12))
        k, rows = hooklib.every_site([pc], run)
        c.update(k)
    # every quadrant from synthetic starts: the corners and edges of the view, the steepest and flattest slopes
    for pc, R, mem, code in states[:1]:
        for qi, q in enumerate(QUADS):
            for x, y, ex, ey, slope in ((0, 0, 207, 111, 0xFF), (207, 111, 0, 0, 0x01), (100, 50, 207, 111, 0x80),
                                        (100, 50, 0, 0, 0x80), (0, 111, 207, 0, 0xC0), (207, 0, 0, 111, 0x40),
                                        (5, 5, 5, 5, 0x10)):
                m = bytearray(mem)
                m[S('local.var.end.x')], m[S('local.var.end.y')] = ex, ey
                if qi + 1 in (1, 3):
                    ok = ey >= y
                elif qi + 1 in (6, 7):
                    ok = y >= ey
                elif qi + 1 in (2, 8):
                    ok = ex >= x
                else:
                    ok = x >= ex
                if not ok:
                    continue
                R2 = list(R)
                R2[5], R2[7] = x, y
                R2[21] = slope              # E' (SkoolKit's alternate E)
                # the routine returns to the address on the stack: a known one
                m[R2[12]], m[R2[12] + 1] = 0x00, 0xC0
                mb = bytes(m)
                fl, st, wr = _site_run(patch, q, R2, mb, code, 0)
                px = [p for p in truth_pixels(mb.__getitem__, wr) if p]
                col = colour(mb.__getitem__)
                back = L2_BANK1 if st.code[patch.syms['v_back'] - 0x2000] else L2_BANK0
                want = {(VIEW_X + a, VIEW_Y + b): col for a, b in px} if patch.on else {}
                got = l2_pixels(st.writes, back)
                bad = fl + (['pixels differ (%d got, %d want)' % (len(got), len(want))] if got != want else [])
                c['edge case q%d %s' % (qi + 1, 'FAIL!' if bad else 'ok')] += 1
                if bad and c['edge examples'] < 4:
                    c['edge examples'] += 1
                    c['  q%d from (%d,%d) to (%d,%d) slope %02X: %s' % (qi + 1, x, y, ex, ey, slope, bad[0][:80])] += 1
    return c


def _broken(patch, sym, new, skip=0):
    q = copy.copy(patch)
    a = patch.syms[sym] - 0x2000 + skip
    ram = bytearray(patch.ram)
    ram[a:a + len(new)] = new
    q.ram = ram
    return q


def negative_patches(patch):
    no_site = copy.copy(patch)
    no_site.sites = [s for s in patch.sites if s[0] != QUADS[0]]
    return [('lines never plotted', _broken(patch, 'plot', b'\xc9')),
            ('clear never wipes', _broken(patch, 'wipe', b'\xc9')),
            ('buffers never swapped', _broken(patch, 'swap.neg_swap', b'\x00\x00\x00')),
            ('wrong outdoor colour', _broken(patch, 'colour.neg_col', b'\x3e\xff')),
            ('hook leaves the CPU at 28 MHz', _broken(patch, 'line.neg_spd', bytes(4), 1)),
            ('lines never noted', _broken(patch, 'note', b'\xc9')),
            ('changes of view not timed to the beam', _broken(patch, 'beam', b'\xaf\xc9')),
            ('swap inside the view', _broken(patch, 'off_view', b'\xc9')),
            ('quadrant 1 site not applied', no_site)]


def auto(a, z80, name, out, say):
    import hashlib
    import json
    from . import z80tonex as zt
    from . import nextboot
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : mercenary (the lines in colour on a Layer 2 overlay over the unchanged view)')
    plain = os.path.join(str(out), name + '.nex')
    zt.convert(str(z80), plain, None, True, quiet=True, keep_printer_buffer=True)
    _pc, t0, tn = nextboot.tail_of(plain)
    bad = nextboot.check(plain, str(z80), tail=(t0, t0 + tn))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    lin = os.path.join(str(out), name + '_sprites.nex')
    zt.convert(str(z80), lin, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    _pc, t0, tn = nextboot.tail_of(lin)
    bad2 = nextboot.check(lin, str(z80), patch, tail=(t0, t0 + tn))
    say('Lines     : %s  %s  boot %s' % (os.path.basename(lin), md5(lin), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    ok = not bad and not bad2
    say('Colours   : %s' % COLOUR_NOTE)
    toggles = {}
    b0 = open(lin, 'rb').read()
    alt = {}
    for key, what, kw in ((ON_TOGGLE, ON_WHAT, dict(on=False)), (FAST_TOGGLE, FAST_WHAT, dict(fast=True))):
        q = Patch(**kw)
        f = os.path.join(str(out), name + ('_original.nex' if 'on' in kw else '_fast.nex'))
        zt.convert(str(z80), f, None, True, quiet=True, patch=q, keep_printer_buffer=True)
        b1 = open(f, 'rb').read()
        nd = sum(1 for x, y in zip(b0, b1) if x != y) if len(b0) == len(b1) else -1
        say('Toggle    : "%s" %s  %s  %s' % (key, os.path.basename(f), md5(f),
                                             'the base with 1 byte changed (the option byte)' if nd == 1 else
                                             'NOT one byte from the base (%d)' % nd))
        ok = ok and nd == 1
        toggles[key] = dict(logic='fast' in kw, what=what, default=os.path.basename(f), loading=None, colours={})
        alt[key] = q
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(lin), plain=os.path.basename(plain), colours={}, toggles=toggles,
                       other=[]), f, indent=1)
    neg_out = {}
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        quick = max(quick, MIN_FRAMES) if quick else None
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['layer checks'] or not c['line pixels compared']:
            fails['no line shown: nothing verified'] = 1
        visiblecheck.report(runchecks.RUN, 'the view\'s 14 x 26 colour cells after every copy, the build\'s against the '
                            'original\'s (the hook memory compare); the lines are on Layer 2 and write no attribute',
                            c['visible: cells checked'], c['visible: cells with a line colour (build)'], 0,
                            'the lines have no colour cell of their own in the original: no line routine writes an '
                            'attribute (they set bits in the 1-bit back buffer; the view\'s colours come from the room and '
                            'the interrupt\'s own fill)')
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        b = beam_cases(patch, states)
        fails.update({k: v for k, v in b.items() if k.endswith('!')})
        w = window_cases(patch, states)
        fails.update({k: v for k, v in w.items() if k.endswith('!')})
        for key, q in alt.items():
            oc = verify(q, r, stop=min(quick or 6000, 6000))[0]
            oc.update(beam_cases(q, states))
            fails.update({key + ' toggle: ' + k: v for k, v in oc.items() if k.endswith('!')})
            say('Toggle    : "%s" verified over %d frames, %d lines, %d layer checks' % (
                key, oc['frames'], sum(v for k, v in oc.items() if k.startswith('lines, q')), oc['layer checks']))
        for nm, q in negative_patches(patch):
            nc = verify(q, r, stop=MIN_FRAMES)[0]
            neg_out[nm] = any(k.endswith('!') for k in nc) or any(k.endswith('!') for k in unit_tests(q, states[:6])) \
                or any(k.endswith('!') for k in beam_cases(q, states))
        say('Units     : %d cases%s; pace window %s' % (
            sum(v for k, v in u.items() if not k.startswith('  ')),
            '' if not any(k.endswith('!') for k in u) else ' (failures %s)' % [k for k in u if k.endswith('!')][:3],
            dict(w)))
        say('Beam      : %d copies and %d hidings of Layer 2 entered at every part of the frame: %s' % (
            b['beam cases, copy'], b['beam cases, hiding Layer 2'],
            'every frame shows one whole view' if not any(k.endswith('!') for k in b) else
            'FAILED %s' % {k: v for k, v in b.items() if k.endswith('!')}))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d lines, %d line pixels, %d clears, %d copies (layer checks), %d layer pixels'
            ' -> %s' % (os.path.basename(str(r)), c['frames'], sum(v for k, v in c.items() if k.startswith('lines, q')),
                        c['line pixels compared'], c['clear checks'], c['layer checks'], c['layer pixels compared'],
                        'IDENTICAL' if not fails else 'FAILED %s' % str(fails)[:600]))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames',):
                say('            %s: %s' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    if neg_out:
        runchecks.negatives(runchecks.RUN, neg_out)
        missed = sorted(nm for nm, v in neg_out.items() if v is not True)
        say('Negatives : %d of %d caught%s' % (len(neg_out) - len(missed), len(neg_out),
                                               '; not caught: %s' % ', '.join(missed) if missed else ''))
        ok = ok and not missed
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
