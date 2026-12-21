"""Rebelstar - 1 Player (Firebird, 1986, 48K) - engine 'rebelstar': the units as hardware sprites over the game's own
unchanged tiles. Facts and design: games/rebelstar.md; hooks: asm/rebelstar_hooks.asm; sites: docs/sites/rebelstar.json
("register": true; no game address stands in this module).

The game draws its 11 x 11 view as 16 x 16 tiles: the tile lookup (element id -> graphic and attribute from the tile
table) calls the tile drawer, which prints four 8 x 8 chars. The build changes no screen byte. The unit hook at the
tile lookup shows sprite k = 11 x row + column over a unit tile (id 200-254, a graphic of the unit range, paper 0, no
flash: an opaque 4-bit pattern, ink pixels in the tile's ink, the rest black) and hides it for any other tile there.
The char hook hides the sprite of a view cell another caller prints into; the clear hook hides all. The two view
redraws run at 28 MHz and wait on the video line until the original's time has passed. R is kept everywhere (the
game takes random numbers from R).

NXC option `Faster computer turns` (off by default; its own build, OptPatch): while the computer-turn flag is set the
pause returns at once (R advanced as the original's), the computer's turn runs at 28 MHz, the sound at 3.5 MHz.

The verifier replays the recording on the ORIGINAL game. At every hook site it runs the original and the patched code
from the same state to the same return point and compares registers (R included), memory and the sprite attributes
with a model the original's own run builds (the rules above applied at each tile lookup, char print and clear it runs);
after each redraw every shown sprite's pixels and colour are compared with the original's screen cell.
"""
import collections
import copy
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable

ENGINE = 'rebelstar'
T = sitetable.load(ENGINE)
S = T.site
TILE, DRAWER, CHAR, CLEAR = S('local.tile.lookup'), S('plotter.entry'), S('local.char.print'), S('screen.clear')
RED, RED2 = S('local.view.redraw'), S('local.col.redraw')
PAUSE, AI, AI_RET, SND = S('local.pause'), S('local.ai.entry'), S('local.ai.ret') + 7, S('sound.play')
FLAG, VCELL, CCELL = S('local.turn.flag'), S('local.view.cell'), S('local.char.cell')
TABLE, G0 = S('local.tile.table'), S('gfx.table')
TABLES = (S('local.table.normal'), S('local.table.fire'))
TILE_RET = TILE + 24
DRAWS = (DRAWER + 17, DRAWER + 26, DRAWER + 36, DRAWER + 45)
NPAT, NCELL, UNIT_LO, UNIT_X = 49, 121, 200, 255   # not-address: patterns, view cells, unit ids
RAM = hwaddr.BANK_SIZE
ROM_ORG = 0x386E                # not-address: the 48K ROM's free 0xFF block, alt ROM image (asm ROM_ORG)
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
PAT_PAGE = 26                   # not-address: the patterns' page (bank 13; asm PAT_PAGE)
CMP = hooklib.CMP_R             # every register, R included (A1: exec.game_reads_r true), not T / MEMPTR
PC, SP, TT = 24, 12, 25         # not-address: SkoolKit register indexes
LIMIT = 60000000                # not-address: instructions of one hooked call (the computer's turn is long)
DEAD = {'redraw': 96, 'ai': 160, 'sound': 96}      # not-address: stack bytes below the final SP a wrapper may leave different
FRAME_T = 69888                 # not-address: T a 48K frame
T_LINE = 224                    # not-address: T a 48K video line
PAL = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF]
KINDS = {TILE: 'tile', CHAR: 'char', CLEAR: 'clear', RED: 'redraw', RED2: 'redraw', PAUSE: 'pause', AI: 'ai', SND: 'sound'}
HOOKS = {TILE: 'v_id', CHAR: 'v_chr', CLEAR: 'v_clr', RED: 'v_red', RED2: 'v_red2', PAUSE: 'v_pause', AI: 'v_ai', SND: 'v_snd'}
DEFAULT_SITES = (TILE, CHAR, CLEAR, RED, RED2)
OPTION_SITES = DEFAULT_SITES + (PAUSE, AI, SND)
INTERIORS = {a + k: a for a in OPTION_SITES for k in (1, 2)}   # a patched site's 2nd/3rd byte -> the site
OPTION_MENU = 'Faster computer turns'
OPTION_WHAT = ('the computer\'s turn without its pauses and its thinking at 28 MHz (the sound at 3.5 MHz); the same '
               'moves and results as the original (R kept); off by default')


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_rebelstar(snap):
    return T.accepts(snap)


def _view(ram):
    class View:
        machine = '48K'
        memory = bytes(RAM) + bytes(ram)
    return View


def patterns(get):
    """The NPAT tile graphics from G0 as 4-bit 16 x 16 patterns: 1 = ink, 2 = paper (both opaque). A graphic is four
    8 x 8 chars of 8 bytes: top left, top right, bottom left, bottom right."""
    out = bytearray()
    for n in range(NPAT):
        g = G0 + 32 * n
        for y in range(16):
            for x in range(0, 16, 2):
                px = []
                for xx in (x, x + 1):
                    b = get(g + 8 * (2 * (y >> 3) + (xx >> 3)) + (y & 7))
                    px.append(1 if b >> (7 - (xx & 7)) & 1 else 2)
                out.append(px[0] << 4 | px[1])
    return bytes(out)


class Patch:
    """The default build: unit, char, clear and redraw hooks. option=True: the NXC option build (+ pause, AI, sound)."""
    name = 'Rebelstar: the units -> hardware sprites over the unchanged tiles (alt ROM hooks)'

    def __init__(self, prof=None, option=False, source=None):
        from .z80tonex import rom48
        self.prof = prof or load_profile()
        self.option = option
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        p = self.syms['pal'] - self.syms['setup']
        if list(self.stub_extra[p:p + 16]) != PAL:
            raise ValueError('the hooks\' palette is not PAL')
        self.setup_call = self.syms['setup']
        self.hook_page_data = b''
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True         # NEXLOAD clears 0x5B00-0x5BFF; the stub puts the snapshot's bytes back
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free (0xFF) in the 48K ROM')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        self.set_rom(self.rom_code)
        jp = lambda t: b'\xC3' + t.to_bytes(2, 'little')
        self.sites = [(a, _orig3(a), jp(self.syms[HOOKS[a]])) for a in (OPTION_SITES if option else DEFAULT_SITES)]
        self.pat = bytes(NPAT * 128)
        self.extra_banks = {}
        if source:
            from skoolkit.snapshot import Snapshot
            m = Snapshot.get(str(source)).memory
            self.pat = patterns(lambda a: m[a])

    def set_rom(self, code):
        from .z80tonex import rom48
        page = bytearray(rom48()[0x2000:RAM])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
        self.page = bytes(page)
        self.rom_code = bytes(code)

    def apply(self, snap):
        from . import tailplace
        if snap.is128:
            raise ValueError('the Rebelstar patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_view(ram))
        if bad:
            raise ValueError('not the Rebelstar 1-player dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.pat = patterns(lambda a: ram[a - RAM])
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.info = tailplace.place(self, snap)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192),
                            PAT_PAGE // 2: self.pat + bytes(RAM - len(self.pat))}


def _orig3(a):
    for name in T.sites:
        if T.site(name) == a and T.expected(name):
            return T.expected(name)[:3]
    raise KeyError('%04X not in the sites table' % a)


# ---- machines for one hook event ----------------------------------------------------------------------------------------
class _O:
    """The original: an overlay over the live memory; ROM writes counted, dropped."""
    def __init__(s, get):
        s.get, s.ov, s.romw = get, {}, 0

    def __getitem__(s, a):
        v = s.ov.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if a < hwaddr.SCREEN:
            s.romw += 1
        else:
            s.ov[a] = v

    def __len__(s):
        return 65536


class _P(_O):
    """The patched build: the alt ROM image below 0x4000, the patched sites."""
    def __init__(s, get, alt, psite):
        _O.__init__(s, get)
        s.alt, s.psite = alt, psite

    def __getitem__(s, a):
        if a < hwaddr.SCREEN:
            return s.alt[a]
        v = s.ov.get(a)
        if v is not None:
            return v
        v = s.psite.get(a)
        return s.get(a) if v is None else v


class _Ports:
    def __init__(s):
        s.ports = []

    def read_port(s, regs, port):
        return 0xFF

    def write_port(s, regs, port, value, *x):
        s.ports.append((port & 0xFF, value))


class NM(hooklib.NextModel):
    """The Next for the patched run: hooklib's model, the beeper and other game ports recorded."""
    def __init__(s, sim, ns):
        hooklib.NextModel.__init__(s, sim, speed=ns.speed)
        s.attrs, s.pattern = ns.attrs, ns.pattern
        s.ports = []

    def write_port(s, regs, port, value, *x):
        if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA, hwaddr.PORT_SPRITE_SLOT) or port & 0xFF in (0x57, 0x5B, 0x6B):   # not-address: sprite attribute, pattern, DMA ports
            return hooklib.NextModel.write_port(s, regs, port, value, *x)
        s.ports.append((port & 0xFF, value))


class Ns:
    """The Next side lasting from event to event: sprite attributes, patterns, speed."""
    def __init__(s, patch):
        s.attrs = [[0] * 5 for _ in range(128)]
        s.pattern = bytearray(16384)            # not-address: pattern RAM
        s.pattern[:len(patch.pat)] = patch.pat
        s.speed = 0

    def copy(s):
        q = copy.copy(s)
        q.attrs = [list(a) for a in s.attrs]
        q.pattern = bytearray(s.pattern)
        return q


def _rw():
    from .sk import rw_simulator
    return rw_simulator()


def alt_of(patch):
    from .z80tonex import rom48
    alt = bytearray(rom48())
    alt[0x2000:RAM] = patch.page
    return alt


def psites(patch):
    return {a + k: b for a, old, new in patch.sites for k, b in enumerate(new)}


def _prep(patch):
    patch.alt = alt_of(patch)
    patch.psite = psites(patch)
    return patch


def _run(sim, ret, sp, on_pc=None, limit=LIMIT):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[PC] != ret or R[SP] != sp:
        if on_pc:
            on_pc(R[PC], sim)
        ops[mem[R[PC]]]()
        n += 1
        if n > limit:
            return False
    return True


# ---- the model: which sprites the original's own run calls for ------------------------------------------------------------
def unit_sprite(get, ident, row, col):
    """-> (x, y, palette offset, pattern) for a unit tile at view cell (row, col), else None."""
    if ident < UNIT_LO or ident == UNIT_X:
        return None
    e = (get(TABLE) | get(TABLE + 1) << 8) + 3 * ident
    g, attr = get(e) | get(e + 1) << 8, get(e + 2)
    d = g - G0
    if attr & 0xB8 or d < 0 or d % 32 or d // 32 >= NPAT:
        return None
    return (16 * col + 40, 16 * row + 40, (attr & 7) | (8 if attr & 0x40 else 0), d // 32)


class Model:
    def __init__(s):
        s.want = [None] * NCELL
        s.c = collections.Counter()

    def on_pc(s, pc, sim):
        R, m = sim.registers, sim.memory
        get = m.__getitem__
        if pc == TILE:
            row, col = get(VCELL), get(VCELL + 1)
            if row < 11 and col < 11:
                s.want[11 * row + col] = unit_sprite(get, R[0], row, col)     # A is register 0
                s.c['tile lookups'] += 1
                s.c['unit tiles'] += s.want[11 * row + col] is not None
        elif pc == CHAR:
            sp = R[SP]
            ret, ret2 = get(sp) | get(sp + 1) << 8, get(sp + 2) | get(sp + 3) << 8
            if ret in DRAWS and ret2 == TILE_RET:
                return
            row, col = get(CCELL) - 1, get(CCELL + 1) - 1
            if 0 <= row < 22 and 0 <= col < 22:
                s.want[11 * (row >> 1) + (col >> 1)] = None
                s.c['view prints by others'] += 1
        elif pc == CLEAR:
            s.want = [None] * NCELL


def shown(ns):
    """-> {k: (x, y, palette offset, pattern)} of the visible sprites, problems."""
    out, bad = {}, []
    for k, a in enumerate(ns.attrs):
        if not a[3] & 0x80:
            continue
        if k >= NCELL:
            bad.append('sprite %d past the view slots shown' % k)
            continue
        if not (a[3] & 0x40 and a[4] & 0x80) or a[2] & 0x0F or a[4] & 0x3F:
            bad.append('sprite %d not a plain 4-bit 16 x 16 sprite' % k)
        out[k] = (a[0], a[1], a[2] >> 4, (a[3] & 63) << 1 | (a[4] >> 6 & 1))
    return out, bad


def compare_layer(ns, want):
    got, bad = shown(ns)
    w = {k: v for k, v in enumerate(want) if v is not None}
    for k in sorted(set(got) | set(w)):
        if got.get(k) != w.get(k):
            bad.append('sprite %d: shown %s, the original calls for %s' % (k, got.get(k), w.get(k)))
    return bad


def _scr(row, col, y):
    """The screen byte of char row/col, pixel row y (0-7)."""
    return hwaddr.SCREEN | (row & 0x18) << 8 | y << 8 | (row & 7) << 5 | col


def pixel_check(ns, get, c):
    """Every shown sprite against the original's screen cell: ink pixel where the screen has ink, the colour the tile's
    attribute shows. -> failures."""
    bad = []
    got, _b = shown(ns)
    for k, (x, y, off, n) in got.items():
        r0, c0 = (y - 40) // 8 + 1, (x - 40) // 8 + 1
        for cy in range(2):
            for cx in range(2):
                at = get(hwaddr.ATTR + 32 * (r0 + cy) + c0 + cx)
                if (at & 7) | (8 if at & 0x40 else 0) != off or at & 0xB8:
                    bad.append('sprite %d colour %d, the screen cell attribute %02X' % (k, off, at))
                miss = 0
                for py in range(8):
                    b = get(_scr(r0 + cy, c0 + cx, py))
                    for px in range(8):
                        v = ns.pattern[n * 128 + (8 * cy + py) * 8 + (8 * cx + px) // 2]
                        v = v >> 4 if px % 2 == 0 else v & 15
                        if (v == 1) != bool(b >> (7 - px) & 1) or v not in (1, 2):
                            miss += 1
                            if miss == 1:
                                bad.append('sprite %d pixel (%d, %d) differs from the screen' % (k, 8 * cx + px, 8 * cy + py))
                c['visible cells checked'] += 1
                c['visible cells figure-coloured in the original'] += 1     # the unit's ink cell under the sprite
                c['visible cells still figure-coloured'] += miss > 0       # a ULA pixel shows through or differs
        if len(bad) > 4:
            break
    return bad[:5]


def _stop(pc, R, get):
    sp = R[SP]
    if pc in (TILE, CLEAR):
        return pc + 3, sp
    if pc == CHAR:
        return pc + 3, (sp - 6) & 0xFFFF
    return get(sp) | get(sp + 1) << 8, (sp + 2) & 0xFFFF


def event(patch, pc, get, R, ns, model, c, Sim=None):
    """The original and the patched code from this state to the site's return point. -> failures."""
    from .simpool import machine
    Sim = Sim or _rw()
    kind = KINDS[pc]
    ret, rsp = _stop(pc, R, get)
    fl = []
    o = _O(get)
    so = machine(Sim, o, list(R), 'rb-o')
    po = _Ports()
    so.set_tracer(po)
    if not _run(so, ret, rsp, model.on_pc if model else None):
        return ['original did not reach the return point']
    p = _P(get, patch.alt, patch.psite)
    sp_ = machine(Sim, p, list(R), 'rb-p')
    speed = ns.speed
    nm = NM(sp_, ns)
    try:
        if not _run(sp_, ret, rsp):
            return ['hook did not reach the return point']
    except Exception as x:                     # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]]
    ns.speed = nm.nr[7] & 3
    for i in CMP:
        if so.registers[i] != sp_.registers[i]:
            fl.append('register %d: original %04X, patched %04X' % (i, so.registers[i], sp_.registers[i]))
            if i == 15:
                c['R: add %s to the %s delta' % (hooklib.r_check(so.registers[15], sp_.registers[15]), kind)] += 1
    if ns.speed != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.speed))
    if p.romw or o.romw != p.romw:
        fl.append('ROM writes differ')
    if po.ports != nm.ports:
        fl.append('port writes differ %s %s' % (po.ports[:3], nm.ports[:3]))
    top = sp_.registers[SP]
    dead = DEAD.get(kind, 64)
    for a in set(o.ov) | set(p.ov):
        if top - dead <= a < top:
            continue
        if o[a] != p[a]:
            fl.append('memory %04X: original %02X, patched %02X' % (a, o[a], p[a]))
            break
    c['memory bytes compared'] += len(set(o.ov) | set(p.ov))
    t_orig = so.registers[TT] - R[TT]
    real = nm.now()
    c['original T, ' + kind] += t_orig
    c['real T, ' + kind] += int(real)
    if kind == 'redraw':
        c['redraw T min'] = min(c['redraw T min'] or 1 << 30, t_orig)
        c['redraw T max'] = max(c['redraw T max'], t_orig)
        if speed == 0 and not (t_orig - T_LINE <= real <= t_orig + 3 * T_LINE + 600):
            fl.append('redraw time outside the pace window: original %d T, patched %d T' % (t_orig, real))
        elif speed == 0:
            c['redraws in the pace window'] += 1
    if kind == 'pause' and speed == 0 and not get(FLAG):     # the human turn keeps the original's pause time
        if not (t_orig - T_LINE <= real <= t_orig + T_LINE):
            fl.append('pause time in the human turn: original %d T, patched %d T' % (t_orig, real))
    if model is not None:
        fl += compare_layer(ns, model.want)
        c['layer checks'] += 1
        if kind == 'redraw':
            fl += pixel_check(ns, o.__getitem__, c)
    return fl


# ---- the replay ---------------------------------------------------------------------------------------------------------
def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the recording on the original; at every hook site the original against the patched code (registers incl.
    R, memory but dead stack, ports, speed, the sprite layer against the model; after each redraw every sprite's pixels
    against the screen). Also keeps computer-turn entry states (collect) for the option's unit cases.
    -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    _prep(patch)
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    cnt = collections.Counter()
    sites = {a for a, o, n in patch.sites}
    watch = sites | {AI}

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = h.last = 0
            h.until = None
            h.ns = Ns(patch)
            h.model = Model()

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            patch.pat = patterns(lambda a: sim.memory[a])       # the tile graphics (no code writes them)
            h.ns, h.model, h.until = Ns(patch), Model(), None
            c['segments'] += 1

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
            last, h.last = h.last, pc
            if pc in INTERIORS and not INTERIORS[pc] <= last < pc:     # reached other than by running the site's bytes
                cnt[pc] += 1
            if h.until is not None:
                if (pc, h.R[SP]) == h.until:
                    h.until = None
                else:
                    return
            if pc in INTERIORS:
                return
            if pc not in watch:
                return
            R = list(h.R)
            kind = KINDS[pc]
            if collect and sum(1 for x in states if x[0] == pc) < collect and (c[kind] % 5 == 0 or pc == AI):
                states.append((pc, R, bytes(h.get(a) for a in range(65536)), h.ns.copy(), list(h.model.want)))
            if pc not in sites:
                c['computer turns seen'] += pc == AI
                return
            c[kind] += 1
            c['first hook frame'] = c['first hook frame'] or h.frame
            if kind == 'clear' and shown(h.ns)[0]:
                c['clears with sprites shown'] += 1
            fl = event(patch, pc, h.get, R, h.ns, h.model, c)
            for k in fl:
                h.fail('%s: %s' % (kind, k.split(':')[0] if k.startswith(('memory', 'register', 'sprite')) else k), (k,))
            if fl:                              # on from the model, so one fault is not counted at every later check
                h.resync()
            if kind in ('redraw', 'ai', 'sound', 'pause'):
                h.until = _stop(pc, R, h.get)
            c['most sprites on show'] = max(c['most sprites on show'], len(shown(h.ns)[0]))

        def resync(h):
            for k, a in enumerate(h.ns.attrs):
                v = h.model.want[k] if k < NCELL else None
                a[:] = [0] * 5 if v is None else [v[0], v[1], v[2] << 4, 0xC0 | v[3] >> 1, 0x80 | (v[3] & 1) << 6]

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    c.update(h.model.c)
    for a in INTERIORS:
        if cnt[a]:
            c['jump into a patched instruction (%04X)!' % a] += 1
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- cases the recording may not reach, the broken builds ------------------------------------------------------------
def _case(patch, st, pc=None, poke=None, regs=None, speed=0, all_shown=False, model=True):
    """One event from a captured state (PC set to pc, memory poked, registers set) -> (failures, Ns, Counter)."""
    _prep(patch)
    pc0, R, mem, ns0, want = st
    mem = bytearray(mem)
    for a, v in (poke or {}).items():
        mem[a] = v
    R = list(R)
    for i, v in (regs or {}).items():
        R[i] = v
    pc = pc0 if pc is None else pc
    R[PC] = pc
    ns = ns0.copy()
    ns.speed = speed
    m = Model()
    m.want = list(want)
    if all_shown:
        for k in range(NCELL):
            v = (16 * (k % 11) + 40, 16 * (k // 11) + 40, 4, 0)
            m.want[k] = v
            ns.attrs[k] = [v[0], v[1], v[2] << 4, 0xC0, 0x80]
    c = collections.Counter()
    fl = event(patch, pc, mem.__getitem__, R, ns, m if model else None, c)
    return fl, ns, c, m


def _state_of(states, pc):
    return [s for s in states if s[0] == pc]


def unit_tests(patch, states):
    """Captured states: every hook at the four CPU speeds (same result, the caller's speed back); the clear from states
    with every sprite shown (hooklib.hide_cases); the unit hook for each id, both tables, three view cells; the char hook
    into a view cell from another caller and from the drawer; each redraw from several view origins and both tables
    (identical screen, memory, R; time in the pace window). Option build: the pause for R 0-255 in both turns, the sound,
    and the computer's turn from a captured entry, original against the option: memory 0x5B00-0xFFFF, registers and R
    at its return. -> Counter (failures end in '!')."""
    c = collections.Counter()

    def fails(name, fl):
        c['cases'] += 1
        if fl:
            c['%s FAIL!' % name] += 1
            if c['  example'] < 6:
                c['  example'] += 1
                c['  %s: %s' % (name, fl[:2])] += 1
        else:
            c['%s ok' % name] += 1

    sites = [a for a, o, n in patch.sites]
    for pc in sites:
        sts = _state_of(states, pc)
        if not sts or KINDS[pc] == 'ai':
            continue

        def run(site, clock, st=sts[0]):
            fl, ns, cc, m = _case(patch, st, speed=clock)
            for k in fl:
                c['%s at clock %d: %s FAIL!' % (KINDS[site], clock, k[:60])] += 1
            return ns.speed, (shown(ns)[0], tuple(fl))
        k, rows = hooklib.every_site([pc], run)
        c.update(k)
    clr = _state_of(states, CLEAR) or _state_of(states, TILE)
    if clr:
        def hide_run(pc, st, speed):
            fl, ns, cc, m = _case(patch, st, pc=CLEAR, speed=speed, all_shown=True, model=False)
            return fl, [k for k in shown(ns)[0]]
        c.update(hooklib.hide_cases(clr, {CLEAR: 'clear'}, hide_run))
    tl = _state_of(states, TILE)
    if tl:
        ids = [0, 100, 167, 186] + list(range(187, 256))
        for table in TABLES:
            for row, col in ((0, 0), (5, 7), (10, 10), (11, 3)):
                for i in ids:
                    fl, ns, cc, m = _case(patch, tl[0], poke={TABLE: table & 255, TABLE + 1: table >> 8, VCELL: row,
                                                             VCELL + 1: col}, regs={0: i})
                    fails('unit hook, id %d' % i, fl)
                    c['unit hook shows a sprite'] += m.want[11 * row + col] is not None if row < 11 else 0
    ch = _state_of(states, CHAR)
    if ch:
        st = ch[0]
        sp = st[1][SP]
        for r, cl in ((1, 1), (6, 13), (22, 22), (23, 5), (0, 0), (12, 24)):
            for ret, ret2 in ((0x1234, 0x5678), (DRAWS[1], TILE_RET), (DRAWS[2], 0x5678)):   # not-address: other callers
                poke = {CCELL: r, CCELL + 1: cl, sp: ret & 255, sp + 1: ret >> 8, sp + 2: ret2 & 255, sp + 3: ret2 >> 8}
                fl, ns, cc, m = _case(patch, st, poke=poke, all_shown=True)
                fails('char hook', fl)
    rd = _state_of(states, RED) + _state_of(states, RED2)
    for st in rd[:2]:
        for table in TABLES:
            for org in (0, 200, 1000, 2000):    # not-address: map cells
                poke = {TABLE: table & 255, TABLE + 1: table >> 8, S('local.view.origin'): org & 255,
                        S('local.view.origin') + 1: org >> 8}
                for pc in (RED, RED2):
                    fl, ns, cc, m = _case(patch, st, pc=pc, poke=poke)
                    fails('redraw', fl)
                    c['redraw unit sprites'] += sum(1 for v in m.want if v is not None)
                    c['visible cells checked'] += cc['visible cells checked']
    if patch.option:
        anyst = (_state_of(states, TILE) or states)[:1]
        for st in anyst:
            sp = st[1][SP]
            for flag in (0, 1):
                for r in range(256):
                    poke = {FLAG: flag, (sp - 2) & 0xFFFF: 0x34, (sp - 1) & 0xFFFF: 0x12}   # not-address: a return address
                    fl, ns, cc, m = _case(patch, st, pc=PAUSE, poke=poke, regs={15: r, SP: (sp - 2) & 0xFFFF}, model=False)
                    fails('pause, flag %d' % flag, fl)
        for st in _state_of(states, SND)[:2]:
            for clock in (0, 3):
                fl, ns, cc, m = _case(patch, st, speed=clock, model=False)
                fails('sound at clock %d' % clock, fl)
        for st in _state_of(states, AI)[:1]:
            fl, ns, cc, m = _case(patch, st, model=False)
            fails('computer turn (option against the original)', fl)
            c['computer turn T, original'] = cc['original T, ai']
            c['computer turn T, option (real)'] = cc['real T, ai']
    return c


def _broken(patch, sym, off, new):
    q = copy.copy(patch)
    code = bytearray(patch.rom_code)
    a = patch.syms[sym] - ROM_ORG + off
    code[a:a + len(new)] = new
    q.set_rom(bytes(code))
    return q


NEEDS = {'clear leaves the sprites': 'clears with sprites shown'}    # a real-recording negative is reached only then


def negative_patches(patch):
    no_site = copy.copy(patch)
    no_site.sites = [s for s in patch.sites if s[0] != TILE]
    out = [('unit sprite never shown', _broken(patch, 'v_id.neg_v', 1, b'\x40')),
           ('sprite one pixel right', _broken(patch, 'v_id.neg_x', 1, b'\x29')),
           ('unit hook loses R', _broken(patch, 'v_id.neg_r', 2, bytes((patch.rom_code[patch.syms['v_id.neg_r'] - ROM_ORG + 2] + 1 & 255,)))),
           ('view print leaves the sprite', _broken(patch, 'v_chr.neg_c', 4, b'\x37')),
           ('clear leaves the sprites', _broken(patch, 'v_clr', 13, b'\x37')),
           ('redraw not padded', _broken(patch, 'neg_pad', 13, b'\x18')),
           ('unit site not applied', no_site)]
    if patch.option:
        out += [('pause skipped in the human turn', _broken(patch, 'v_pause.neg_f', 0, b'\x18')),
                ('fast pause loses R', _broken(patch, 'v_pause.neg_r', 2, bytes((patch.rom_code[patch.syms['v_pause.neg_r'] - ROM_ORG + 2] + 1 & 255,))))]
    return out


def boot_checks(nex, z80, patch):
    from . import tailplace
    bad = []
    for nexload in (False, True):
        bad += [(nexload,) + (tuple(x) if isinstance(x, (list, tuple)) else (x,)) for x in
                tailplace.boot_check(nex, z80, copy.deepcopy(patch), nexload=nexload)]
    return bad


def auto(a, z80, name, out, say):
    from . import tailplace, visiblecheck, z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (unit tiles -> sprites over the unchanged tiles; padded 28 MHz view redraw; option build: %s)'
        % (ENGINE, OPTION_MENU))
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = tailplace.PlainAltrom(keep_printer_buffer=True)
    pp.uses_printer_buffer = True
    zt.convert(z80, plain, None, True, quiet=True, patch=pp)
    bad = boot_checks(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = boot_checks(spr, z80, patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    say(tailplace.line(patch.info))
    opt = Patch(option=True)
    of = os.path.join(out, name + '_faster_turns.nex')
    zt.convert(z80, of, None, True, quiet=True, patch=opt)
    bad3 = boot_checks(of, z80, opt)
    say('Option    : %s  %s  boot %s (NXC option: %s, off)' % (os.path.basename(of), md5(of), 'OK' if not bad3 else
                                                                'MISMATCH %s' % str(bad3[:3])[:200], OPTION_MENU))
    ok = not bad and not bad2 and not bad3
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex',
            'toggles': {OPTION_MENU: {'logic': False, 'what': OPTION_WHAT, 'on': name + '_faster_turns.nex'}}}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    windows = [{}]                              # per control: the real recording, then the unit cases (over_windows)
    rzx = list(a.rzx or [])
    quick = getattr(a, 'quick', None)
    states = []
    for r in rzx:
        cc, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        cover = cc['tile'] and cc['char'] and cc['redraw'] and cc['unit tiles']
        ok = ok and not fails and bool(cover)
        say('Verify    : %s  %d frames; tile lookups %d (unit tiles %d), char prints %d (into the view by others %d), '
            'clears %d, redraws %d (%d in the pace window, original %d-%d T), layer checks %d, memory bytes %d, most '
            'sprites %d, computer turns seen %d -> %s' % (
                os.path.basename(r), cc['frames'], cc['tile'], cc['unit tiles'], cc['char'], cc['view prints by others'],
                cc['clear'], cc['redraw'], cc['redraws in the pace window'], cc['redraw T min'], cc['redraw T max'],
                cc['layer checks'], cc['memory bytes compared'], cc['most sprites on show'], cc['computer turns seen'],
                'IDENTICAL' if not fails and cover else 'FAILED %s' % (fails or 'no unit tile or redraw reached')))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
        for k, v in cc.items():
            if k.startswith('R: add'):
                say('            %s (%d)' % (k, v))
        tc = {k: cc['original T, ' + k] for k in ('tile', 'char', 'clear', 'redraw')}
        rc = {k: cc['real T, ' + k] for k in tc}
        extra = sum(rc.values()) - sum(tc.values())
        say('Pace      : hook T over the original %d (%s) = %.0f T a frame, %.2f%% of a 69,888 T frame (the redraws '
            'padded: real / original %.4f)' % (extra, ', '.join('%s %d' % (k, rc[k] - tc[k]) for k in tc),
                                                extra / max(cc['frames'], 1), 100.0 * extra / max(cc['frames'], 1) / FRAME_T,
                                                rc['redraw'] / max(tc['redraw'], 1)))
        visiblecheck.report(runchecks.RUN, 'after each view redraw every shown unit sprite against the original\'s screen '
                            'cells under it: every one of the 64 pixels opaque (ink where the screen has ink, the rest '
                            'black paper), the colour the cell\'s attribute shows; a cell with any pixel that differs or '
                            'lets the ULA through counts as still figure-coloured', cc['visible cells checked'],
                            cc['visible cells still figure-coloured'], cc['visible cells figure-coloured in the original'])
        for n, b in negative_patches(patch):
            nc, nex_ = verify(b, r, stop=min(quick or 900, 900))
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            reached = nc[NEEDS[n]] if n in NEEDS else nc['tile'] + nc['redraw']
            windows[0][n] = (k > 0) if reached else None
            say('            negative, %s: %d failures over %d frames' % (n, k, nc['frames']))
    if not rzx:
        say('Unit      : no recording given: unit cases and negatives need captured states, not run')
        say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
        return ok
    for q, label in ((patch, 'default'), (opt, 'option')):
        u = unit_tests(q, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf
        say('Unit      : %s build, %d cases -> %s' % (label, u['cases'], 'PASS' if not uf else 'FAIL %s' % str(uf)[:400]))
        for k in u:
            if k.startswith('  ') and k != '  example' or k.startswith('computer turn T'):
                say('            %s: %s' % (k.strip(), u[k]))
        for n, b in negative_patches(q):
            if label == 'option' and not n.startswith(('pause', 'fast')):
                continue
            nu = unit_tests(b, states)
            windows.append({n if label == 'default' else '%s (option build)' % n: any(k.endswith('!') for k in nu)})
    outcomes = runchecks.over_windows(windows)
    say('Negative  : %d of %d caught (on the recording or in the unit cases); missed %s; never reached %s' % (
        sum(1 for v in outcomes.values() if v in (True, 'caught')), len(outcomes),
        [n for n, v in outcomes.items() if v in (False, 'missed')], [n for n, v in outcomes.items() if v not in (True, False, 'caught', 'missed')]))
    runchecks.negatives(runchecks.RUN, outcomes)
    ok = ok and all(v in (True, 'caught') for v in outcomes.values()) and len(outcomes) >= 3
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
