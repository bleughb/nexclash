"""Laser Squad (Target Games, 1988, 128K) - engine 'laser_squad': the figures as hardware sprites over the game's own
unchanged tiles. Facts and design: games/laser_squad.md; hooks: asm/laser_squad_hooks.asm; sites:
docs/sites/laser_squad.json ("register": true; no game address stands in this module).

The game draws its 11 x 11 view as 16 x 16 tiles: the element lookup (map byte -> attribute and tile index) calls the
tile drawer, which copies four 8 x 8 cells and sets one attribute on all four. The build changes no screen byte. The
tile hook shows sprite k = 11 x view row + view column over a figure tile (tile index 100-164 or 180, drawn on a view
cell, paper black, no flash: an opaque 4-bit pattern, ink pixels in the tile's ink, the rest black) and hides the
sprites of the view cells any other tile covers. The two print hooks hide the sprite of a view cell printed into; the
clear hook hides all. The four view redraws run at 28 MHz and wait on the video line until the original's time has
passed. R is kept everywhere (the game takes random numbers from R).

The verifier replays the recording on the ORIGINAL game (128K, the replay's own paging). At every hook site it runs the
original and the patched code from the same state to the routine's return and compares registers (R included),
memory and the sprite attributes with a model the original's own run builds (the rules above applied at each tile
draw, print and clear it runs); after each redraw every shown sprite's pixels and colour are compared with the
original's screen cells.
"""
import collections
import copy
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable

ENGINE = 'laser_squad'
T = sitetable.load(ENGINE)
S = T.site
TILE, PRT, BIG, CLEAR = S('plotter.entry'), S('local.char.print'), S('local.big.print'), S('screen.clear')
REDRAWS = (S('local.view.redraw'), S('local.row.redraw'), S('local.scroll.redraw1'), S('local.scroll.redraw2'))
VCELL, TATTR, G0 = S('local.view.cell'), S('local.tile.attr'), S('gfx.table')
FIG_LO, FIG_HI, FIG_X = 100, 164, 180       # not-address: figure tile indexes (asm FIG_*)
NPAT, NCELL = 66, 121                      # not-address: patterns, view cells
RAM = hwaddr.BANK_SIZE
ROM_ORG = 0x386E                # not-address: the 48K ROM's free 0xFF block, alt ROM image (asm ROM_ORG)
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
PAT_PAGE = 26                   # not-address: the patterns' page (bank 13; asm PAT_PAGE)
CMP = hooklib.CMP_R             # every register, R included (A1: exec.game_reads_r true), not T / MEMPTR
PC, SP, TT = 24, 12, 25         # not-address: SkoolKit register indexes
LIMIT = 4000000                 # not-address: instructions of one hooked call
DEAD = {'redraw': 96}           # not-address: stack bytes below the final SP a wrapper may leave different
PAD_LOW = 2200                  # not-address: T a padded redraw may finish early: the original's own redraws spread over
                                # 1815 T (the view's contents), one fixed pad (asm RED_LINES) sits inside the spread
TAIL = 0x5DA3                   # not-address: the start-up tail: the deep stack (SP 0x5E33 at the snapshot), 83 zero bytes
                                # the game writes before it reads them over the whole 49,651-frame recording (B1 scan);
                                # the converter's own choice (just below SP) holds 2 bytes read first
FRAME_T = 70908                 # not-address: T a 128K frame
T_LINE, LINES = 228, 311        # not-address: T a 128K video line, lines a frame
PAL = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF]
KINDS = {TILE: 'tile', PRT: 'print', BIG: 'print', CLEAR: 'clear'}
KINDS.update({a: 'redraw' for a in REDRAWS})
HOOKS = {TILE: 'v_tile', PRT: 'v_prt', BIG: 'v_big', CLEAR: 'v_clr', REDRAWS[0]: 'v_red', REDRAWS[1]: 'v_row',
         REDRAWS[2]: 'v_sc1', REDRAWS[3]: 'v_sc2'}
SITES = (TILE, PRT, BIG, CLEAR) + REDRAWS
INTERIORS = {a + k: a for a in SITES for k in (1, 2)}   # a patched site's 2nd/3rd byte -> the site


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_laser_squad(snap):
    return T.accepts(snap)


def _view(ram):
    class View:
        machine = '128K'
        memory = bytes(RAM) + bytes(ram)
    return View


def pattern_of(tile):
    """Tile index -> sprite pattern number, or None for a tile that is no figure."""
    if FIG_LO <= tile <= FIG_HI:
        return tile - FIG_LO
    if tile == FIG_X:
        return FIG_HI - FIG_LO + 1
    return None


def patterns(get):
    """The NPAT figure graphics as 4-bit 16 x 16 patterns: 1 = ink, 2 = paper (both opaque). A graphic is four 8 x 8
    cells of 8 bytes: top left, top right, bottom left, bottom right."""
    out = bytearray()
    for n in range(NPAT):
        t = FIG_LO + n if n <= FIG_HI - FIG_LO else FIG_X
        g = G0 + 32 * t
        for y in range(16):
            for x in range(0, 16, 2):
                px = []
                for xx in (x, x + 1):
                    b = get(g + 8 * (2 * (y >> 3) + (xx >> 3)) + (y & 7))
                    px.append(1 if b >> (7 - (xx & 7)) & 1 else 2)
                out.append(px[0] << 4 | px[1])
    return bytes(out)


class Patch:
    """The build: tile, print, clear and redraw hooks in the alt ROM image."""
    name = 'Laser Squad: the figures -> hardware sprites over the unchanged tiles (alt ROM hooks)'

    def __init__(self, prof=None):
        from .z80tonex import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['squad_rom'])
        self.stub_extra = bytes.fromhex(h['squad_setup'])
        p = self.syms['pal'] - self.syms['setup']
        if list(self.stub_extra[p:p + 16]) != PAL:
            raise ValueError('the hooks\' palette is not PAL')
        self.setup_call = self.syms['setup']
        self.hook_page_data = b''
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True         # the snapshot holds data in 0x5B00-0x5BFF (NEXLOAD clears it)
        self.tail_addr = TAIL
        self.regblock = ROM_ORG + len(self.rom_code)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free (0xFF) in the 48K ROM')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        self.set_rom(self.rom_code)
        jp = lambda t: b'\xC3' + t.to_bytes(2, 'little')
        self.sites = [(a, _orig3(a), jp(self.syms[HOOKS[a]])) for a in SITES]
        self.pat = bytes(NPAT * 128)
        self.extra_banks = {}

    def set_rom(self, code):
        from .z80tonex import rom48
        page = bytearray(rom48()[0x2000:RAM])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
        self.page = bytes(page)
        self.rom_code = bytes(code)

    def apply(self, snap):
        from . import tailplace
        if not snap.is128 or snap.port7ffd & 0x17 != 0x10:
            raise ValueError('the Laser Squad patch expects the 128K snapshot with ROM 1 and bank 0 paged')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_view(ram))
        if bad:
            raise ValueError('not the Laser Squad 128K dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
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
    """The patched build: the hook bytes in the alt ROM image, the ROM below them; the patched sites."""
    def __init__(s, get, rom, lo, psite):
        _O.__init__(s, get)
        s.rom, s.lo, s.hi, s.psite = rom, lo, lo + len(rom), psite

    def __getitem__(s, a):
        if a < hwaddr.SCREEN:
            return s.rom[a - s.lo] if s.lo <= a < s.hi else s.get(a)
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
    """The Next for the patched run: hooklib's model (128K video timing), other game ports recorded."""
    def __init__(s, sim, ns):
        hooklib.NextModel.__init__(s, sim, speed=ns.speed, t_line=T_LINE, lines=LINES)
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


def psites(patch):
    return {a + k: b for a, old, new in patch.sites for k, b in enumerate(new)}


def _prep(patch):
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
def _cellk(row, col):
    """Char row / column (1-22) -> the view cell's sprite number, or None outside the view."""
    if 1 <= row <= 22 and 1 <= col <= 22:
        return 11 * ((row - 1) >> 1) + ((col - 1) >> 1)
    return None


def tile_sprite(tile, row, col, attr):
    """-> (x, y, palette offset, pattern) for a figure tile on a view cell, else None."""
    n = pattern_of(tile)
    if n is None or not (row & col & 1) or row > 21 or col > 21 or attr & 0xB8:
        return None
    return (8 * col + 32, 8 * row + 32, (attr & 7) | (8 if attr & 0x40 else 0), n)


class Model:
    def __init__(s):
        s.want = [None] * NCELL
        s.c = collections.Counter()

    def hide(s, row, col):
        k = _cellk(row, col)
        if k is not None:
            s.want[k] = None

    def on_pc(s, pc, sim):
        R, m = sim.registers, sim.memory
        get = m.__getitem__
        row, col = get(VCELL), get(VCELL + 1)
        if pc == TILE:
            v = tile_sprite(R[0], row, col, get(TATTR))      # A is register 0
            s.c['tile draws'] += 1
            if v is not None:
                s.want[_cellk(row, col)] = v
                s.c['figure tiles'] += 1
            else:
                for dr in (0, 1):
                    for dc in (0, 1):
                        s.hide(row + dr, col + dc)
        elif pc == PRT:
            s.hide(row, col)
            s.c['prints into the view'] += _cellk(row, col) is not None
        elif pc == BIG:
            s.hide(row, col)
            s.hide(row + 1, col)
            s.c['prints into the view'] += _cellk(row, col) is not None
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
    """Every shown sprite against the original's screen cells: ink pixel where the screen has ink, the colour the
    cell's attribute shows. -> failures."""
    bad = []
    got, _b = shown(ns)
    for k, (x, y, off, n) in got.items():
        r0, c0 = (y - 32) // 8, (x - 32) // 8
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
                c['visible cells figure-coloured in the original'] += 1     # the figure's ink cell under the sprite
                c['visible cells still figure-coloured'] += miss > 0       # a ULA pixel shows through or differs
        if len(bad) > 4:
            break
    return bad[:5]


def _stop(pc, R, get):
    """Every hooked routine is compared at its return to the caller."""
    sp = R[SP]
    return get(sp) | get(sp + 1) << 8, (sp + 2) & 0xFFFF


def event(patch, pc, get, R, ns, model, c, Sim=None):
    """The original and the patched code from this state to the routine's return. -> failures."""
    from .simpool import machine
    Sim = Sim or _rw()
    kind = KINDS[pc]
    ret, rsp = _stop(pc, R, get)
    fl = []
    o = _O(get)
    so = machine(Sim, o, list(R), 'ls-o')
    po = _Ports()
    so.set_tracer(po)
    if not _run(so, ret, rsp, model.on_pc if model else None):
        return ['original did not reach the return point']
    p = _P(get, patch.rom_code, ROM_ORG, patch.psite)
    sp_ = machine(Sim, p, list(R), 'ls-p')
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
                c['R: add %s to the %s delta (%s)' % (hooklib.r_check(so.registers[15], sp_.registers[15]), kind,
                                                       HOOKS[pc])] += 1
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
        name = HOOKS[pc]
        c['redraw T min ' + name] = min(c['redraw T min ' + name] or 1 << 30, t_orig)
        c['redraw T max ' + name] = max(c['redraw T max ' + name], t_orig)
        if speed == 0 and not (t_orig - PAD_LOW <= real <= t_orig + 3 * T_LINE + 600):
            fl.append('redraw time outside the pace window: original %d T, patched %d T' % (t_orig, real))
        elif speed == 0:
            c['redraws in the pace window'] += 1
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
    against the screen). -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    _prep(patch)
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    cnt = collections.Counter()
    sites = {a for a, o, n in patch.sites}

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
            return h.mem[a]

        def before(h, pc):
            last, h.last = h.last, pc
            if pc in INTERIORS and not INTERIORS[pc] <= last < pc:     # reached other than by running the site's bytes
                cnt[pc] += 1
            if h.until is not None:
                if (pc, h.R[SP]) == h.until:
                    h.until = None
                else:
                    return
            if pc in INTERIORS or pc not in sites:
                return
            R = list(h.R)
            kind = KINDS[pc]
            if collect and sum(1 for x in states if x[0] == pc) < collect and c[kind] % 5 == 0:
                states.append((pc, R, bytes(h.get(a) for a in range(65536)), h.ns.copy(), list(h.model.want)))
            c[kind] += 1
            c['first hook frame'] = c['first hook frame'] or h.frame
            if kind == 'clear' and shown(h.ns)[0]:
                c['clears with sprites shown'] += 1
            fl = event(patch, pc, h.get, R, h.ns, h.model, c)
            for k in fl:
                h.fail('%s: %s' % (kind, k.split(':')[0] if k.startswith(('memory', 'register', 'sprite')) else k), (k,))
            if fl:                              # on from the model, so one fault is not counted at every later check
                h.resync()
            h.until = _stop(pc, R, h.get)       # nested sites run inside the event (the model saw them)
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
    """One event from a captured state (PC set to pc, memory poked, registers set) -> (failures, Ns, Counter, Model)."""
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
    with every sprite shown (hooklib.hide_cases); the tile hook for figure and other tiles at view cells, odd and even
    cells and outside the view, black and coloured paper; each print hook into and outside the view with every sprite
    shown. -> Counter (failures end in '!')."""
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

    for pc in [a for a, o, n in patch.sites]:
        sts = _state_of(states, pc)
        if not sts:
            continue

        def run(site, clock, st=sts[0]):
            fl, ns, cc, m = _case(patch, st, speed=clock)
            for k in fl:
                c['%s at clock %d: %s FAIL!' % (HOOKS[site], clock, k[:60])] += 1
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
        tiles = [0, 1, 34, 99, 100, 101, 130, 164, 165, 171, 179, 180, 181, 184]
        # rows 0-22 only: a tile at row 23 runs its bottom half off the screen, and the original then reads its row
        # table past the end (into the patched print site's bytes) - the game never draws one there
        for row, col in ((1, 1), (11, 13), (21, 21), (4, 12), (2, 3), (22, 5), (0, 0), (5, 24)):
            for attr in (0x45, 0x07, 0x56, 0xC5):
                for t in tiles:
                    fl, ns, cc, m = _case(patch, tl[0], poke={VCELL: row, VCELL + 1: col, TATTR: attr}, regs={0: t},
                                          all_shown=True)
                    fails('tile hook, tile %d' % t, fl)
                    c['tile hook shows a sprite'] += tile_sprite(t, row, col, attr) is not None
    for pc in (PRT, BIG):
        st = (_state_of(states, pc) or [None])[0]
        if st is None:
            continue
        # the 8 x 16 printer covers rows E and E+1: row 23 runs off the screen (the game never prints one there)
        for r, cl in ((1, 1), (6, 13), (22, 22), (23 if pc == PRT else 22, 5), (0, 0), (12, 24), (21, 2)):
            fl, ns, cc, m = _case(patch, st, poke={VCELL: r, VCELL + 1: cl}, all_shown=True)
            fails('%s hook' % HOOKS[pc], fl)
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
    return [('figure sprite never shown', _broken(patch, 'v_tile.neg_v', 1, b'\x40')),
            ('sprite one pixel right', _broken(patch, 'v_tile.neg_x', 1, b'\x21')),
            ('tile hook loses R', _broken(patch, 'v_tile.neg_r', 2, bytes((patch.rom_code[patch.syms['v_tile.neg_r'] - ROM_ORG + 2] + 1 & 255,)))),
            ('view print leaves the sprite', _broken(patch, 'hidecell.neg_c', 0, b'\x00\x00\x00')),
            ('clear leaves the sprites', _broken(patch, 'hide_sprites', 3, b'\x00\x00\x00\x00')),
            ('redraw not padded', _broken(patch, 'neg_pad', 13, b'\x18')),
            ('tile site not applied', no_site)]


def boot_checks(nex, z80, patch):
    from . import tailplace
    bad = []
    for nexload in (False, True):
        bad += [(nexload,) + (tuple(x) if isinstance(x, (list, tuple)) else (x,)) for x in
                tailplace.boot_check(nex, z80, copy.deepcopy(patch), nexload=nexload)]
    return bad


def other_banks_check(nex, z80, patch):
    """nextboot.check compares banks 5, 2 and the one at 0xC000; the 128K game's other banks must come through the
    build unchanged too (the NEX's own banks against the snapshot's). -> problems"""
    from . import nextboot, z80tonex as zt
    s = zt.Z80Snapshot(z80)
    banks = nextboot.load_nex(nex)[0]
    return [('bank %d differs' % b,) for b in (1, 3, 4, 6, 7) if b in banks and bytes(banks[b]) != bytes(s.banks[b])]


def auto(a, z80, name, out, say):
    from . import visiblecheck, z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (figure tiles -> sprites over the unchanged tiles; padded 28 MHz view redraws)' % ENGINE)
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    from . import tailplace
    pp = tailplace.PlainAltrom(keep_printer_buffer=True)
    pp.uses_printer_buffer = True
    pp.tail_addr = TAIL
    zt.convert(z80, plain, None, True, quiet=True, patch=pp)
    bad = boot_checks(plain, z80, pp) + other_banks_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = boot_checks(spr, z80, patch) + other_banks_check(spr, z80, patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    from . import tailplace
    say(tailplace.line(patch.info))
    ok = not bad and not bad2
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex'}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    windows = [{}]
    rzx = list(a.rzx or [])
    quick = getattr(a, 'quick', None)
    states = []
    for r in rzx:
        cc, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        cover = cc['tile'] and cc['redraw'] and cc['figure tiles']
        ok = ok and not fails and bool(cover)
        say('Verify    : %s  %d frames; tile draws %d (figure tiles %d), prints %d (into the view %d), clears %d, '
            'redraws %d (%d in the pace window), layer checks %d, memory bytes %d, most sprites %d -> %s' % (
                os.path.basename(r), cc['frames'], cc['tile draws'], cc['figure tiles'], cc['print'],
                cc['prints into the view'], cc['clear'], cc['redraw'], cc['redraws in the pace window'],
                cc['layer checks'], cc['memory bytes compared'], cc['most sprites on show'],
                'IDENTICAL' if not fails and cover else 'FAILED %s' % (fails or 'no figure tile or redraw reached')))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
        for k, v in sorted(cc.items()):
            if k.startswith(('R: add', 'redraw T')):
                say('            %s (%d)' % (k, v))
        tc = {k: cc['original T, ' + k] for k in ('tile', 'print', 'clear', 'redraw')}
        rc = {k: cc['real T, ' + k] for k in tc}
        extra = sum(rc.values()) - sum(tc.values())
        say('Pace      : hook T over the original %d (%s) = %.0f T a frame, %.2f%% of a %d T frame (the redraws '
            'padded: real / original %.4f)' % (extra, ', '.join('%s %d' % (k, rc[k] - tc[k]) for k in tc),
                                                extra / max(cc['frames'], 1), 100.0 * extra / max(cc['frames'], 1) / FRAME_T,
                                                FRAME_T, rc['redraw'] / max(tc['redraw'], 1)))
        visiblecheck.report(runchecks.RUN, 'after each view redraw every shown figure sprite against the original\'s '
                            'screen cells under it: every one of the 64 pixels opaque (ink where the screen has ink, '
                            'the rest black paper), the colour the cell\'s attribute shows; a cell with any pixel that '
                            'differs or lets the ULA through counts as still figure-coloured', cc['visible cells checked'],
                            cc['visible cells still figure-coloured'], cc['visible cells figure-coloured in the original'])
        for n, b in negative_patches(patch):
            nc, nex_ = verify(b, r, stop=min(quick or 2500, 2500))
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            reached = nc[NEEDS[n]] if n in NEEDS else nc['tile'] + nc['redraw']
            windows[0][n] = (k > 0) if reached else None
            say('            negative, %s: %d failures over %d frames' % (n, k, nc['frames']))
    if not rzx:
        say('Unit      : no recording given: unit cases and negatives need captured states, not run')
        say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
        return ok
    u = unit_tests(patch, states)
    uf = {k: v for k, v in u.items() if k.endswith('!')}
    ok = ok and not uf
    say('Unit      : %d cases -> %s' % (u['cases'], 'PASS' if not uf else 'FAIL %s' % str(uf)[:400]))
    for k in u:
        if k.startswith('  ') and k != '  example':
            say('            %s: %s' % (k.strip(), u[k]))
    for n, b in negative_patches(patch):
        nu = unit_tests(b, states)
        windows.append({n: any(k.endswith('!') for k in nu)})
    outcomes = runchecks.over_windows(windows)
    say('Negative  : %d of %d caught (on the recording or in the unit cases); missed %s; never reached %s' % (
        sum(1 for v in outcomes.values() if v in (True, 'caught')), len(outcomes),
        [n for n, v in outcomes.items() if v in (False, 'missed')], [n for n, v in outcomes.items() if v not in (True, False, 'caught', 'missed')]))
    runchecks.negatives(runchecks.RUN, outcomes)
    ok = ok and all(v in (True, 'caught') for v in outcomes.values()) and len(outcomes) >= 3
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
