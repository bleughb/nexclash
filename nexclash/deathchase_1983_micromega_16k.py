"""Deathchase (Micromega, 1983, 16K) - engine 'deathchase_1983_micromega_16k': the two enemy bikes as hardware sprites over
the game's own forest. Facts and design: games/deathchase_1983_micromega_16k.md; hooks:
asm/deathchase_1983_micromega_16k_hooks.asm; sites: docs/sites/deathchase_1983_micromega_16k.json (no game address stands in
this module: the variables are read from operands of instructions the sites table proves by bytes and the build never patches).

The forest pass (local.pass.entry) redraws 30 tree columns; per column it calls the bike drawer (plotter.entry), which ORs the
bike's graphic into character row 11 (and stores row 12 for a near bike) and paints the cells' ink with the bike's colour.
The game's shot reads those screen pixels and the painted ink to tell what it hit (local.shot.test), so the build keeps the
screen memory exactly as the original's: the hooks only add sprites. Per drawn bike: a figure sprite (the graphic in the colour
the original shows) and one tree sprite per drawn cell (the cell's other pixels in the cell's ink from before the paint), so
no tree pixel shows the bike's ink. The pass hook hides a bike the pass did not draw; the clear hook hides all six sprites.
Hooks live in the alt ROM image (the 48K ROM's free 0xFF block); the start-up tail goes where tailplace puts it.

The verifier replays the recording on the ORIGINAL game (C simulator). At every drawer call it runs the original and the
patched drawer from the same state to the caller's return and compares registers, memory and the sprite layer with a model
built from the original's memory. The pass hook is checked in full for its first FULL_PASSES calls, then as prologue (the
displaced LD IX, the return address pushed) and epilogue (h_ppost from the original's return state): the Nemesis shortcut.
"""
import collections
import copy
import hashlib
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable

ENGINE = 'deathchase_1983_micromega_16k'
T = sitetable.load(ENGINE)
S = T.site
PLOT = S('plotter.entry')
PASS = S('local.pass.entry')
CLEAR = S('screen.clear')
_PL = T.expected('plotter.entry')
_CO = T.expected('local.plotter.colour')
_PB = T.expected('local.pass.bikes')
_PA = T.expected('local.pass.entry')
_CL = T.expected('screen.clear')
_w = lambda b, k: int.from_bytes(b[k:k + 2], 'little')
SIZEV = _w(_PL, 7)              # the drawer's LD A,(size) operand
GFXS = _w(_PL, 10)              # the drawer's LD DE,(small graphics) operand
GFXL = _w(_PL, 20)              # the drawer's LD DE,(large graphics) operand
FRAMEV = _w(_PL, 28)            # the drawer's LD A,(frame) operand
COLV = _w(_CO, 3)               # the drawer's LD A,(bike colour) operand
COLS = (_w(_PB, 1), _w(_PB, 23))    # the pass's LD A,(bike column) operands: bike 0, bike 1
TABLE = S('local.column.table')
RAM = hwaddr.BANK_SIZE
SCR1 = hwaddr.SCREEN + 0x800    # not-address: the screen's middle third (rows 8-15)
ATT1 = hwaddr.ATTR + 0x100      # not-address: attributes of rows 8-15
ROM_ORG = 0x386E                # not-address: the 48K ROM's free 0xFF block, alt ROM image (asm ROM_ORG)
ROM_READ = 0x3CDD               # not-address: the explosion (0x6AC2) reads ROM bytes from here on: hooks end below
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
SPR_X0 = 32                     # not-address: sprite coordinate of the screen's left / top edge
PATT_HALF = 128                 # not-address: bytes of one 4-bit pattern
NSPR = 6                        # not-address: sprites used: 3 per bike
CMP = tuple(hooklib.CMP)        # all but R (the game never reads R: A1 exec.game_reads_r false), T, MEMPTR
INTERIORS = {PLOT + 1: PLOT, PLOT + 2: PLOT, PASS + 1: PASS, PASS + 2: PASS, CLEAR + 1: CLEAR, CLEAR + 2: CLEAR}
SITES_HOOK = {PLOT: 'bike', PASS: 'pass', CLEAR: 'clear'}
COLOURS = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF]  # ULA colours
STACK_SLACK = 96                # not-address: stack bytes below the final SP a hook may leave different
LIMIT = 3000000                 # not-address: instruction budget of one hooked call
FULL_PASSES = 2                 # not-address: passes checked in full before the prologue / epilogue shortcut
CALLS = (0xCD, 0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC)     # CALL nn and CALL cc,nn opcodes


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_deathchase_1983_micromega_16k(snap):
    return T.accepts(snap)


def _view(ram):
    class View:
        machine = '48K'
        memory = bytes(RAM) + bytes(ram)
    return View


class Patch:
    name = 'Deathchase: the enemy bikes -> hardware sprites over the unchanged forest (alt ROM hooks)'

    def __init__(self, prof=None):
        from .z80tonex import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        if self.stub_extra[-16:] != bytes(COLOURS):
            raise ValueError('the hooks\' colour table is not COLOURS')
        self.setup_call = self.syms['setup']
        self.hook_page_data = b''
        self.uses_printer_buffer = True         # the game uses 0x5B00-0x5BFF (0x64BC, 0x5E1F)
        self.keep_printer_buffer = True         # NEXLOAD clears 0x5B00-0x5BFF; the stub puts the snapshot's bytes back
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 + 100 > ROM_READ:     # not-address: register block + the tail restore's room
            raise ValueError('ROM hooks too long: they would cover ROM bytes the explosion reads')
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free (0xFF) in the 48K ROM')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        page = bytearray(rom[0x2000:RAM])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        jp = lambda t: b'\xC3' + t.to_bytes(2, 'little')
        self.sites = [(PLOT, _PL[:3], jp(self.syms['h_bike'])), (PASS, _PA[:3], jp(self.syms['h_pass'])),
                      (CLEAR, _CL[:3], jp(self.syms['h_clear']))]
        self.extra_banks = {}

    def apply(self, snap):
        from . import tailplace
        if snap.is128:
            raise ValueError('Deathchase patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_view(ram))
        if bad:
            raise ValueError('not the Deathchase dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])
        self.info = tailplace.place(self, snap)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}


# ---- machines for one hook event ----------------------------------------------------------------------------------------

class Ns:
    """The Next side that lasts from event to event: sprite attributes, pattern RAM, NR 7."""

    def __init__(self):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(16384)         # not-address: the pattern RAM (the set-up clears it)
        self.nr = {7: 0}

    def copy(self):
        q = Ns()
        q.attrs = [list(a) for a in self.attrs]
        q.pattern, q.nr = bytearray(self.pattern), dict(self.nr)
        return q


class _O:
    """The original: an overlay over the live memory."""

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


def _run(sim, ret, sp, on_pc=None):
    """Run to PC == ret with SP == sp. on_pc(sim) before every instruction (the original's drawer calls)."""
    from skoolkit.simutils import PC, SP
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not (R[PC] == ret and R[SP] == sp):
        if on_pc:
            on_pc(sim)
        ops[mem[R[PC]]]()
        n += 1
        if n > LIMIT:
            return False
    return True


# ---- the model: what the hooks must show --------------------------------------------------------------------------------

def draws(size):
    """The drawer's own test: 'small' (CP 2 / JP M), 'large' (CP 4 / JP M) or None (RET)."""
    if (size - 2) & 0x80:
        return 'small'
    if (size - 4) & 0x80:
        return 'large'
    return None


def _offset(attr):
    return (attr & 7) | (8 if attr & 0x40 else 0)


def _ycell(low):
    return ((low & 0xE0) >> 2) + 96             # not-address: middle third's 8 rows * 8 + the top edge 32


def _pattern(rows):
    pat = bytearray(PATT_HALF)
    for r, b in enumerate(rows):
        for c in range(4):
            pat[r * 8 + c] = (b >> (7 - 2 * c) & 1) << 4 | (b >> (6 - 2 * c) & 1)
    return bytes(pat)


def bike_model(m, col, a0):
    """m: memory after the drawer (get), col: the column it was called with, a0: (row 11, row 12) attributes before.
    -> None (nothing drawn) or {'sprites': {sprite: (attributes, pattern) or None (hidden)}, 'cells': [...]}."""
    size = m(SIZEV)
    kind = draws(size)
    if kind is None:
        return None
    f = (m(FRAMEV) + 1) & 255
    if kind == 'small':
        gfx = (GFXS + ((3 * size + f) * 8 & 255)) & 0xFFFF       # GFXS is the LD DE,nn immediate: the table itself
        row12 = False
    else:
        c2 = (size + 0xFE) & 255
        gfx = (GFXL + ((3 * c2 + f) & 255) * 16) & 0xFFFF
        row12 = m(SCR1 + 0x100 + ((col + 0xA0) & 255)) == 0     # not-address: the drawer's row 13 test, pixel line 1
    low = (col + 0x60) & 255
    low12 = (low + 0x20) & 255
    g11 = [m((gfx + r) & 0xFFFF) for r in range(8)]
    g12 = [m((gfx + 8 + r) & 0xFFFF) for r in range(8)] if row12 else [0] * 8
    k = 3 * (m(COLV) & 1)
    x = (low & 31) * 8 + SPR_X0
    at = lambda spr, y, attr: [x & 255, y, _offset(attr) << 4 | x >> 8, 0xC0 | spr, 0x80]
    p11 = [m(SCR1 + (r << 8) + low) for r in range(8)]
    p12 = [m(SCR1 + (r << 8) + low12) for r in range(8)]
    sp = {k: (at(k, _ycell(low), m(ATT1 + low)), _pattern(g11 + g12)),
          k + 1: (at(k + 1, _ycell(low), a0[0]), _pattern([p & ~g & 255 for p, g in zip(p11, g11)] + [0] * 8)),
          k + 2: (at(k + 2, _ycell(low12), a0[1]), _pattern([p & ~g & 255 for p, g in zip(p12, g12)] + [0] * 8))
          if row12 else None}
    cells = [(low, p11, g11, a0[0], m(ATT1 + low))] + ([(low12, p12, g12, a0[1], m(ATT1 + low12))] if row12 else [])
    return {'sprites': sp, 'cells': cells, 'kind': kind, 'bike': k // 3}


def pass_end_model(m):
    """-> sprites the pass hook hides: those of a bike the pass did not draw."""
    out = []
    for b, a in enumerate(COLS):
        col = m(a)
        if not (1 <= col <= 30 and draws(m(SIZEV))):     # not-address: the pass's columns 1-30
            out += [3 * b, 3 * b + 1, 3 * b + 2]
    return out


def apply_model(want, sprites):
    for i, v in sprites.items():
        if v is None:
            want.pop(i, None)
        else:
            want[i] = v


def check_layer(ns, want, c):
    """want {sprite: (attributes, pattern)}: exactly these sprites shown, with these bytes. -> failures"""
    fl = []
    for i in range(128):
        a = ns.attrs[i]
        if not a[3] & 0x80:
            if i in want:
                fl.append(('sprite not shown', i))
            continue
        if i not in want:
            fl.append(('sprite shown that the model hides', i))
            continue
        at, pat = want[i]
        if list(a) != at:
            fl.append(('sprite attributes', i, a, at))
        got = bytes(ns.pattern[i * 256:i * 256 + PATT_HALF])
        if got != pat:
            fl.append(('sprite pixels', i))
        c['sprite pixels compared'] += 256
    return fl


def shown_offset(ns, x, y):
    """The palette offset of the top sprite pixel at screen pixel (x, y) in the patched layer, or None (the ULA shows)."""
    for i in range(NSPR - 1, -1, -1):
        a = ns.attrs[i]
        if not a[3] & 0x80:
            continue
        sx = (a[0] | (a[2] & 1) << 8) - SPR_X0
        sy = a[1] - SPR_X0
        dx, dy = x - sx, y - sy
        if 0 <= dx < 16 and 0 <= dy < 16:
            n = a[3] & 63
            b = ns.pattern[n * 256 + dy * 8 + dx // 2]
            if (b >> 4 if dx % 2 == 0 else b & 15):
                return a[2] >> 4
    return None


def visible_cells(ns, mod, c):
    """Visible colour of every set pixel of each drawn cell: a tree pixel must not show the bike's colour where the
    original's paint changed the cell's colour. Counts the original's figure-coloured cells too."""
    for low, p, g, a0, a1 in mod['cells']:
        x0 = (low & 31) * 8
        y0 = _ycell(low) - SPR_X0
        c['visible cells checked'] += 1
        painted = _offset(a1) != _offset(a0)
        tree = any(pp & ~gg & 255 for pp, gg in zip(p, g))
        if painted and tree:
            c['visible cells figure-coloured in the original'] += 1
        bad = False
        for r in range(8):
            for b in range(8):
                if not p[r] >> (7 - b) & 1:
                    continue
                o = shown_offset(ns, x0 + b, y0 + r)
                shows = _offset(a1) if o is None else o
                if g[r] >> (7 - b) & 1:
                    continue                    # a bike pixel: shown in the bike's colour, as the original
                if shows != _offset(a0) and painted:
                    bad = True
        c['visible cells still figure-coloured'] += bad


def event(patch, pc, get, R, ns, want, alt, Sim, c, mode='call'):
    """Run the original and the patched code from this state; compare; update ns (patched) and want (the model).
    mode 'call': to the caller's return (drawer, clear, full pass); 'prologue': the pass to its first own instruction;
    'epilogue': h_ppost from the original's return state (R = that state, pc = the pass's return address)."""
    from skoolkit.simutils import SP, PC, C as RC, T as TREG
    from .simpool import machine
    fl = []
    sp0 = R[SP]
    oo = _O(get)
    po = _P(get, alt, psites(patch))
    mods = []
    if mode == 'epilogue':
        ret, stop_sp = pc, sp0
        Rp = list(R)
        Rp[PC] = patch.syms['h_ppost']
        Rp[SP] = (sp0 - 2) & 0xFFFF
        sp = machine(Sim, po, Rp, 'p')
        nm = hooklib.NextModel(sp, speed=ns.nr[7])
        nm.attrs, nm.pattern, nm.nr = ns.attrs, ns.pattern, ns.nr
        speed0 = ns.nr[7]
        if not _run(sp, ret, stop_sp):
            return [('patched never returned',)]
        Ro = list(R)
        c['pass ends'] += 1
        hide = pass_end_model(oo.__getitem__)
        apply_model(want, {i: None for i in hide})
        c['pass ends hiding a bike'] += bool(hide)
    elif mode == 'prologue':
        so = machine(Sim, oo, list(R), 'o')
        hooklib.NextModel(so)
        if not _run(so, PASS + 4, sp0):
            return [('original never reached its second instruction',)]
        sp = machine(Sim, po, list(R), 'p')
        nm = hooklib.NextModel(sp, speed=ns.nr[7])
        nm.attrs, nm.pattern, nm.nr = ns.attrs, ns.pattern, ns.nr
        speed0 = ns.nr[7]
        if not _run(sp, PASS + 4, (sp0 - 2) & 0xFFFF):
            return [('patched never reached the pass',)]
        Ro = so.registers
        if po[(sp0 - 2) & 0xFFFF] | po[(sp0 - 1) & 0xFFFF] << 8 != patch.syms['h_ppost']:
            fl.append(('pass return not h_ppost',))
        c['pass starts'] += 1
    else:
        ret = get(sp0) | get((sp0 + 1) & 0xFFFF) << 8
        stop_sp = (sp0 + 2) & 0xFFFF
        pend = []

        def watch(sim):
            r = sim.registers
            if r[PC] == PLOT:
                lo = (r[RC] + 0x60) & 255       # the column + 0x60
                pend.append((sim.memory[r[SP]] | sim.memory[(r[SP] + 1) & 0xFFFF] << 8, (r[SP] + 2) & 0xFFFF, r[RC],
                             (sim.memory[ATT1 + lo], sim.memory[ATT1 + ((lo + 0x20) & 255)])))
            elif pend and r[PC] == pend[-1][0] and r[SP] == pend[-1][1]:
                _, _, col, a0 = pend.pop()
                m = bike_model(sim.memory.__getitem__, col, a0)
                if m:
                    mods.append(m)
                    apply_model(want, m['sprites'])
        so = machine(Sim, oo, list(R), 'o')
        hooklib.NextModel(so)
        if not _run(so, ret, stop_sp, watch if pc in (PLOT, PASS) else None):
            return [('original never returned',)]
        if pc == PLOT:
            watch(so)                           # the drawer's own return: _run stops before it
        if pc == PASS:
            apply_model(want, {i: None for i in pass_end_model(oo.__getitem__)})
        if pc == CLEAR:
            apply_model(want, {i: None for i in range(NSPR)})
            c['clear calls'] += 1
        sp = machine(Sim, po, list(R), 'p')
        nm = hooklib.NextModel(sp, speed=ns.nr[7])
        nm.attrs, nm.pattern, nm.nr = ns.attrs, ns.pattern, ns.nr
        speed0 = ns.nr[7]
        if not _run(sp, ret, stop_sp):
            return [('patched never returned',)]
        Ro = so.registers
    Rp = sp.registers
    c['hook T'] += Rp[TREG] - (Ro[TREG] if mode != 'epilogue' else R[TREG])
    c['events'] += 1
    for i in CMP:
        if mode == 'prologue' and i == SP:
            continue
        if Ro[i] != Rp[i]:
            fl.append(('register %d' % i, Ro[i], Rp[i]))
            break
    if ns.nr[7] != speed0:
        fl.append(('NR 7 changed', speed0, ns.nr[7]))
    if po.romw != oo.romw:
        fl.append(('ROM writes differ', oo.romw, po.romw))
    top = sp0 if mode == 'prologue' else Rp[SP]  # the prologue's pushed return address sits below the caller's SP
    lo = (top - STACK_SLACK) & 0xFFFF
    for a in set(oo.ov) | set(po.ov):
        if lo <= a < top:
            continue
        e = oo[a]
        g = po.ov[a] if a in po.ov else get(a)
        if e != g:
            fl.append(('memory', '%04X' % a, e, g))
            break
    c['memory bytes compared'] += len(set(oo.ov) | set(po.ov))
    if pc == PLOT and mode == 'call':
        c['bike calls'] += 1
        for m in mods:
            c['bikes drawn, %s' % m['kind']] += 1
            visible_cells(ns, m, c)
    fl += check_layer(ns, want, c)
    return fl


def pass_returns(snap_mem):
    """Return addresses of every CALL to the pass in the snapshot's RAM (the epilogue's trace points)."""
    t = PASS.to_bytes(2, 'little')
    return {a + 3 for a in range(hwaddr.SCREEN, 65536 - 3) if snap_mem[a] in CALLS and bytes(snap_mem[a + 1:a + 3]) == t}


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original (C simulator); at every hook site run original and patched from the same state and compare.
    -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    from .simrun import addr_view
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = alt_of(patch)
    Sim = _rw()
    ns = Ns()
    want = {}
    states = []
    hits = collections.Counter()
    st = {'frame': 0, 'pend': [], 'full': 0}
    rets = pass_returns(addr_view(_rzx_snapshot(rzx_path)))

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_pc(pc, sim):
        from skoolkit.simutils import SP
        R, M = sim.registers, sim.memory
        if pc in rets:
            if st['pend'] and st['pend'][-1] == (R[SP], pc):
                st['pend'].pop()
                for k in event(patch, pc, M.__getitem__, list(R), ns, want, alt, Sim, c, 'epilogue'):
                    fail('pass end: %s' % k[0], k[1:])
            if pc not in SITES_HOOK:
                return
        hits[pc] += 1
        if pc in INTERIORS:
            return
        if collect and c['collected %X' % pc] < collect:
            c['collected %X' % pc] += 1
            states.append((pc, list(R), bytes(M[a] for a in range(65536)), ns.copy(), dict(want)))
        if c['first hook frame'] == 0:
            c['first hook frame'] = st['frame'] + 1
        if pc == CLEAR and c['first clear frame'] == 0:
            c['first clear frame'] = st['frame'] + 1
        if pc == PASS:
            if st['full'] < FULL_PASSES:
                st['full'] += 1
                for k in event(patch, pc, M.__getitem__, list(R), ns.copy(), dict(want), alt, Sim, c):
                    fail('pass in full: %s' % k[0], k[1:])
            for k in event(patch, pc, M.__getitem__, list(R), ns, want, alt, Sim, c, 'prologue'):
                fail('pass start: %s' % k[0], k[1:])
            ret = M[R[SP]] | M[(R[SP] + 1) & 0xFFFF] << 8
            st['pend'].append(((R[SP] + 2) & 0xFFFF, ret))
            return
        for k in event(patch, pc, M.__getitem__, list(R), ns, want, alt, Sim, c):
            fail('%s: %s' % (SITES_HOOK[pc], k[0]), k[1:])

    def frame_end(sim):
        st['frame'] += 1
        c['frames with sprites shown'] += bool(want)
    fc, err = RZ.trace(rzx_path, set(SITES_HOOK) | set(INTERIORS) | rets, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay lost sync: %s!' % err] += 1
    for a, b in INTERIORS.items():
        if hits[a] > hits[b]:
            c['jump into a patched instruction (%X)!' % a] += 1
    c['frames'] = fc
    c['passes left open at the end'] = len(st['pend'])
    c['sprites shown at the end'] = sum(1 for i in range(128) if ns.attrs[i][3] & 0x80)
    c['hooks never run'] = sum(1 for a in SITES_HOOK if not hits[a])
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


def _rzx_snapshot(rzx_path):
    """The recording's start snapshot (SkoolKit Snapshot), through a temporary file."""
    import shutil
    import tempfile
    from skoolkit.snapshot import Snapshot
    from . import rzx as RZ
    d = tempfile.mkdtemp()
    try:
        p, ext = RZ.extract(rzx_path, os.path.join(d, 'start.tmp'))
        q = os.path.join(d, 'start.' + ext)
        os.replace(p, q)
        return Snapshot.get(q)
    finally:
        shutil.rmtree(d, ignore_errors=True)


# ---- unit cases and broken builds -----------------------------------------------------------------------------------------

def _case(patch, st, poke=None, all_shown=False, speed=0, R=None):
    pc, R0, mem, ns, want = st
    mem = bytearray(mem)
    for a, v in (poke or {}).items():
        mem[a] = v
    ns = ns.copy()
    ns.nr[7] = speed
    want = dict(want)
    if all_shown:
        for i in range(NSPR):
            ns.attrs[i][3] |= 0x80
            if i not in want:
                want[i] = (list(ns.attrs[i]), bytes(ns.pattern[i * 256:i * 256 + PATT_HALF]))
    regs = list(R if R is not None else R0)
    c = collections.Counter()
    fl = event(patch, pc, mem.__getitem__, regs, ns, want, alt_of(patch), _rw(), c)
    return fl, c


def unit_tests(patch, states):
    """Cases the recording does not reach: every size (0-4, 0x85: the drawer's signed tests), row 13 empty or not, both
    bikes' colours, columns at and past the pass's edges for the pass end, the clear with every sprite shown (hide case),
    all four CPU speeds."""
    from skoolkit.simutils import PC, SP, C as RC
    c = collections.Counter()
    plots = [s for s in states if s[0] == PLOT]
    clears = [s for s in states if s[0] == CLEAR]
    if not plots:
        c['no captured states for the bike hook!'] += 1
        return c

    def note(name, fl):
        c[name + (' FAIL!' if fl else ' ok')] += 1
        if fl and c['  example'] < 3:
            c['  example'] += 1
            c['  %s: %s' % (name, str(fl[:2])[:160])] += 1
    for st in plots[:2]:
        col = st[1][RC]
        row13 = SCR1 + 0x100 + ((col + 0xA0) & 255)     # not-address: the drawer's row 13 test byte
        for size in (0, 1, 2, 3, 4, 0x85):
            for r13 in (0, 0x18):
                for colour in (6, 1):
                    note('bike, size %d, row 13 %d, colour %d' % (size, r13, colour),
                         _case(patch, st, {SIZEV: size, row13: r13, COLV: colour})[0])
        for frame in (0, 2, 0xFF):
            note('bike, frame %d' % frame, _case(patch, st, {FRAMEV: frame})[0])
        for speed in hooklib.CLOCKS:
            note('bike at speed %d' % speed, _case(patch, st, speed=speed)[0])
    # the pass end: h_ppost from a captured bike state, with the bike columns and size poked
    for st in plots[:2]:
        pc, R0, mem, ns, want = st
        for c1, c2, size in ((0, 0, 1), (1, 30, 2), (31, 15, 3), (30, 0, 4), (12, 31, 0x85), (255, 1, 0)):
            m = bytearray(mem)
            m[COLS[0]], m[COLS[1]], m[SIZEV] = c1, c2, size
            ns2 = ns.copy()
            w2 = {}
            for i in range(NSPR):
                ns2.attrs[i] = [i, 100, 0, 0xC0 | i, 0x80]       # not-address: a shown sprite's attributes
                w2[i] = (list(ns2.attrs[i]), bytes(ns2.pattern[i * 256:i * 256 + PATT_HALF]))
            R = list(R0)
            ret = m[R0[SP]] | m[(R0[SP] + 1) & 0xFFFF] << 8     # the drawer's return: a return state for h_ppost
            R[SP] = (R0[SP] + 2) & 0xFFFF
            R[PC] = ret
            cc = collections.Counter()
            fl = event(patch, ret, m.__getitem__, R, ns2, w2, alt_of(patch), _rw(), cc, 'epilogue')
            note('pass end, columns %d/%d, size %d, every sprite shown' % (c1, c2, size), fl)

    def run(pc, st, speed):
        fl, cc = _case(patch, st, None, all_shown=True, speed=speed)
        return fl, set()
    if clears:
        c.update(hooklib.hide_cases(clears, {CLEAR: 'clear'}, run))
    else:
        c['clear: no captured state (the recording reached no clear), cases from a bike state'] += 1
        for st in plots[:1]:
            pc, R0, mem, ns, want = st
            R = list(R0)
            sp = (R[SP] - 2) & 0xFFFF
            m = bytearray(mem)
            m[sp], m[(sp + 1) & 0xFFFF] = R[PC] & 255, R[PC] >> 8     # a CALL from the drawer's own entry state
            R[SP] = sp
            R[PC] = CLEAR
            for speed in hooklib.CLOCKS:
                fl, cc = _case(patch, (CLEAR, R, bytes(m), ns, want), None, all_shown=True, speed=speed)
                note('clear at speed %d, every sprite shown' % speed, fl)
    c['cases'] = sum(v for k, v in c.items() if k.endswith(' ok') or k.endswith(' FAIL!'))
    return c


NEEDS = {'clear hides one sprite': 'clear calls'}     # a negative the recording reaches only through this counter
BROKEN = (('figure sprite never shown', b'\xf6\xc0', b'\xf6\x40'),
          ('tree pixels not masked', b'\x7e\x2f\xeb\xa6', b'\x7e\x00\xeb\xa6'),
          ('ink bit 2 dropped', b'\xe6\x07\xcb', b'\xe6\x03\xcb'),
          ('second bike never hidden by the pass', b'\x0e\x03\xcd', b'\x0e\x00\xcd'),
          ('clear hides one sprite', b'\x06\x18', b'\x06\x04'),
          ('drawer gets a wrong register', b'\x3e\x60\x26\x48\xc3', b'\x3e\x60\x26\x49\xc3'))


def negative_patches(patch):
    """[(name, broken patch)]: each one byte change in the hook code."""
    out = []
    for name, old, new in BROKEN:
        code = patch.rom_code
        if code.count(old) != 1:
            raise ValueError('negative control %s: pattern not found once in the hook code' % name)
        b = copy.copy(patch)
        k = ROM_ORG - 0x2000 + code.index(old)
        page = bytearray(patch.page)
        page[k:k + len(new)] = new
        b.page = bytes(page)
        out.append((name, b))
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
    say('Engine    : %s (bike drawer -> figure + tree sprites, pass hides undrawn bikes, clear hides; screen bytes unchanged)'
        % ENGINE)
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = tailplace.PlainAltrom(keep_printer_buffer=True)
    pp.uses_printer_buffer = True               # as Patch: the game uses the printer buffer
    zt.convert(z80, plain, None, True, quiet=True, patch=pp)
    bad = boot_checks(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = boot_checks(spr, z80, patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    say(tailplace.line(patch.info))
    ok = not bad and not bad2
    outcomes = {}
    rzx = list(a.rzx or [])
    quick = getattr(a, 'quick', None)
    states = []
    for r in rzx:
        cc, ex, states = verify(patch, r, stop=quick, collect=4)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        cover = cc['bike calls'] and cc['pass starts'] and cc['pass ends']
        ok = ok and not fails and bool(cover)
        say('Verify    : %s  %d frames; passes %d started, %d ended (%d in full, %d hiding a bike), bike calls %d (small %d, '
            'large %d), clear calls %d; %d memory bytes and %d sprite pixels compared; first hook frame %d; frames with '
            'sprites shown %d; sprites shown at the end %d; hook T over the original %d -> %s' % (
                os.path.basename(r), cc['frames'], cc['pass starts'], cc['pass ends'], min(FULL_PASSES, cc['pass starts']),
                cc['pass ends hiding a bike'], cc['bike calls'], cc['bikes drawn, small'], cc['bikes drawn, large'],
                cc['clear calls'], cc['memory bytes compared'], cc['sprite pixels compared'], cc['first hook frame'],
                cc['frames with sprites shown'], cc['sprites shown at the end'], cc['hook T'],
                'IDENTICAL' if not fails and cover else 'FAILED %s' % (fails or 'no pass or bike call reached')))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        visiblecheck.report(runchecks.RUN, 'every set pixel of each cell the bike drawer drew: the top sprite pixel there '
                            '(patched layer) or the ULA ink; a tree pixel in the bike colour where the original painted the '
                            'cell counts', cc['visible cells checked'], cc['visible cells still figure-coloured'],
                            cc['visible cells figure-coloured in the original'])
        nstop = max(cc['first hook frame'], cc['first clear frame']) + 300      # not-address: frames past both firsts
        for n, b in negative_patches(patch):
            nc, nex_ = verify(b, r, stop=nstop)
            reached = nc[NEEDS[n]] > 0 if n in NEEDS else nc['bike calls'] + nc['pass ends'] > 0
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            outcomes['real recording: %s' % n] = (k > 0) if reached else None
            say('            negative, %s: %d failures over %d frames' % (n, k, nc['frames']))
    if not rzx:                                 # a rebuild: the builds and their boot checks only (unit cases need captured states)
        say('Unit      : no recording given: unit cases and negatives need captured states, not run')
        say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
        return ok
    u = unit_tests(patch, states)
    uf = {k: v for k, v in u.items() if k.endswith('!')}
    ok = ok and not uf
    say('Unit      : %d cases -> %s' % (u['cases'], 'PASS' if not uf else 'FAIL %s' % uf))
    for k in u:
        if k.startswith('  ') and k != '  example':
            say('            %s' % k.strip())
    for n, b in negative_patches(patch):
        nu = unit_tests(b, states)
        outcomes['unit cases: %s' % n] = any(k.endswith('!') for k in nu)
    say('Negative  : %d of %d caught; missed %s; never reached %s' % (
        sum(1 for v in outcomes.values() if v is True), len(outcomes),
        [n for n, v in outcomes.items() if v is False], [n for n, v in outcomes.items() if v is None]))
    runchecks.negatives(runchecks.RUN, outcomes)
    ok = ok and all(v is not False for v in outcomes.values()) and sum(v is True for v in outcomes.values()) >= 3
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
