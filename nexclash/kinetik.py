"""Kinetik (Firebird, 1987; a 48K game snapshotted on a 128K machine) engine 'kinetik': the moving figures as hardware
sprites over the game's own screen. Facts and design: games/kinetik.md; hooks: asm/kinetik_hooks.asm; sites: docs/sites/kinetik.json.

The game XORs every figure onto the screen with one plotter that erases a record's old image and draws its new one in one
call (a pool of 10 records). The plotter keeps writing the screen. Two hooks (plotter entry, plotter tail) show the record's
figure as one 16 x 16 sprite (72 patterns: type x shift), with the new image pending while the plot runs; the pool clear and the
room copy hide every figure sprite. The dotted beams (a second one-pixel plotter) stay on the screen.

The game never writes port 0x7FFD, never runs ROM code and plays no AY: nothing needs paging, so the engine brings its own
verify (the generic one refuses 128K). The verifier replays the recording on the ORIGINAL game (C simulator) and at every hook
site runs the displaced original code and the patched hook from the same state; it checks the sprite layer against the XOR rule.
"""
import collections
import hashlib
import os

from . import enginekit, hooklib, hwaddr, sitetable
from .detectors import is_kinetik  # noqa: F401  (the engine's detector lives with the others)

ENGINE = 'kinetik'
T = sitetable.load(ENGINE)
S = T.site
CMP = tuple(hooklib.CMP)

PLOT, EXIT, CLEAR, COPY = S('plotter.entry'), S('plotter.exit'), S('local.figures.clear'), S('copier.entry')
POOL, COUNT, FLAG = S('local.figures.pool'), S('local.figures.count'), S('local.plot.erase_flag')
POS, SPSAVE, GFX, BASEF = S('local.plot.pos'), S('local.plot.sp_save'), S('gfx.table'), S('local.figures.base')
SCRATCH, TAIL, BLANK = S('scratch.area'), S('start.tail'), S('local.plot.blank')
SCRATCH_SIZE = 0xF0                     # not-address: bytes of scratch.area the hooks use (state, tables)
NREC, REC_SIZE = 10, 20                 # not-address: records in the pool, bytes of a record
NTYPE, TYPE_STEP, SHIFT_STEP = 9, 384, 48   # not-address: figure types, bytes of a type's graphics, of one shift
ROWS, WIDTH = 16, 3                     # not-address: rows and bytes across of an image
ROM_ORG = 0x2800                        # not-address: the hooks' origin in the alt ROM image
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their 16K bank
PAT_BANK = 11                           # not-address: the extra bank holding the 72 patterns (pages 22, 23)
BANK_N = hwaddr.BANK_SIZE
MAX_SPRITE_CLEARANCE = 64               # not-address: stack bytes below SP a hook may leave different
INTERIORS = {}
SITES_HOOK = {PLOT: 4, EXIT: 4, CLEAR: 3, COPY: 6}      # not-address: bytes of game code each hook displaces
for _a, _n in SITES_HOOK.items():
    for _k in range(1, _n):
        INTERIORS[_a + _k] = _a
PCS = set(SITES_HOOK) | set(INTERIORS)


def load_profile():
    return enginekit.load_profile(ENGINE)


# ---- images, patterns, tables ----------------------------------------------------------------------------------------

def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


def image_rows(get, ptr):
    """The 16 rows of an image as 24-bit integers (bit 23 = leftmost pixel)."""
    return [get(ptr + r * WIDTH) << 16 | get(ptr + r * WIDTH + 1) << 8 | get(ptr + r * WIDTH + 2) for r in range(ROWS)]


def window(rows):
    """The window offset (0-8) of an image: its ink fits 16 columns from there; None when it cannot."""
    cols = [c for c in range(24) for v in rows if v >> (23 - c) & 1]
    if not cols:
        return 0
    lo = min(min(cols), 8)
    return lo if max(cols) - lo < 16 else None


def pattern_of(rows, lo):
    out = bytearray()
    for v in rows:
        bits = [(v >> (23 - (lo + j)) & 1) if lo + j < 24 else 0 for j in range(16)]
        for j in range(0, 16, 2):
            out.append(bits[j] << 4 | bits[j + 1])
    return bytes(out)


def build_tables(get):
    """-> (patterns 9216 bytes, scratch bytes: state zero + TTYPE + TPAT, per-pattern window offsets)."""
    pats, los = bytearray(), []
    scr = bytearray(SCRATCH_SIZE)
    for t in range(NTYPE):
        base = GFX + t * TYPE_STEP
        for s in range(8):
            rows = image_rows(get, base + s * SHIFT_STEP)
            lo = window(rows)
            if lo is None:
                raise ValueError('image %d/%d: ink wider than 16 columns' % (t, s))
            pats += pattern_of(rows, lo)
            los.append(lo)
            scr[0x20 + t * 8 + s] = t << 4 | lo
    scr[0x10:0x20] = bytes([255]) * 16
    for t in range(NTYPE):
        scr[0x10 + (GFX + t * TYPE_STEP >> 8) - (GFX >> 8)] = t
    return bytes(pats), bytes(scr), los


# ---- the patch --------------------------------------------------------------------------------------------------------

class Patch:
    name = 'Kinetik: figures -> hardware sprites (alt ROM hooks, state in scratch RAM, 72 patterns in an extra bank)'

    def __init__(self, hooks=True):
        self.hooks = hooks
        self.prof = load_profile() if hooks else None
        self.rom_code = bytes.fromhex(self.prof['hooks']['rom']) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in self.prof['hooks']['syms'].items()} if hooks else {}
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) if hooks else b''
        self.setup_call = self.syms['setup'] if hooks else None
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True         # 0x5B18 is read before it is written (the stub puts the page back)
        self.tail_addr = TAIL
        self.max_tail = 80                      # not-address: bytes of zeros at start.tail
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 120 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (0x2000, 0x4000)          # not-address: size, mask or offset
        from skoolkit import ROM128
        rom = open(ROM128[1], 'rb').read()
        page = bytearray(rom[0x2000:0x4000])    # not-address: size, mask or offset
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.altrom_low = (ALT_PAGE + 1, rom[:8192])
        self.sites = []
        self.extra_banks = {}
        self.patterns = self.scratch = b''
        self.los = []

    def hook_sites(self, ram):
        s = self.syms
        j = lambda t: b'\xC3' + t.to_bytes(2, 'little')
        c = lambda t: b'\xCD' + t.to_bytes(2, 'little')
        want = [(PLOT, j(s['e_plot'])), (EXIT, j(s['e_exit'])), (CLEAR, c(s['h_clear'])), (COPY, j(s['e_copy']))]
        return [(a, bytes(ram[a - BANK_N:a - BANK_N + len(n)]), n) for a, n in want]

    def apply(self, snap):
        if snap.is128 and snap.port7ffd & 7:
            raise ValueError('Kinetik entry must have bank 0 paged at C000')
        ram = bytearray(flat_of(snap))
        if self.hooks:
            if any(ram[SCRATCH - BANK_N:SCRATCH - BANK_N + SCRATCH_SIZE]) or any(ram[TAIL - BANK_N:TAIL - BANK_N + self.max_tail]):
                raise ValueError('scratch.area or start.tail is not zero in this snapshot')
            self.sites = self.hook_sites(ram)
            for a, old, new in self.sites:
                if old != T.expected(self._name(a))[:len(new)]:
                    raise ValueError('unexpected code at %04X (%s)' % (a, old.hex()))
            self.patterns, self.scratch, self.los = build_tables(lambda a: ram[a - BANK_N])
            for a, old, new in self.sites:
                ram[a - BANK_N:a - BANK_N + len(new)] = new
            ram[SCRATCH - BANK_N:SCRATCH - BANK_N + SCRATCH_SIZE] = self.scratch
            snap.banks[5] = bytes(ram[:BANK_N])
            snap.banks[2] = bytes(ram[BANK_N:2 * BANK_N])
            snap.banks[0] = bytes(ram[2 * BANK_N:])
            self.extra_banks[PAT_BANK] = self.patterns + bytes(BANK_N - len(self.patterns))
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]

    @staticmethod
    def _name(a):
        return {PLOT: 'plotter.entry', EXIT: 'plotter.exit', CLEAR: 'local.figures.clear', COPY: 'copier.entry'}[a]


class PlainPatch(Patch):
    name = 'Kinetik plain conversion (alt ROM = Sinclair ROM 1)'

    def __init__(self):
        Patch.__init__(self, hooks=False)


# ---- memory views and machines for one hook event -----------------------------------------------------------------------

class Ns:
    """The Next side that lasts from event to event: sprite attributes, pattern RAM, NextReg 7, the hooks' RAM."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(16384)         # not-address: size, mask or offset
        self.pattern[:len(patch.patterns)] = patch.patterns
        self.nr = {7: 0}
        self.scratch = bytearray(patch.scratch)
        self.pace = collections.Counter()

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs = [list(a) for a in self.attrs]
        q.pattern, q.nr, q.scratch = bytearray(self.pattern), dict(self.nr), bytearray(self.scratch)
        q.pace = collections.Counter()
        return q


class _O:
    """The original: an overlay over the live memory."""

    def __init__(s, get):
        s.get, s.ov = get, {}

    def __getitem__(s, a):
        v = s.ov.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        s.ov[a] = v

    def __len__(s):
        return 65536


class _P(_O):
    """The patched build: the alt ROM image below 0x4000, the hooks' RAM from the persistent Ns."""

    def __init__(s, get, alt, ns):
        _O.__init__(s, get)
        s.alt, s.ns, s.romw, s.sw = alt, ns, 0, 0

    def __getitem__(s, a):
        if a < hwaddr.SCREEN:
            return s.alt[a]
        if SCRATCH <= a < SCRATCH + SCRATCH_SIZE:
            return s.ns.scratch[a - SCRATCH]
        return _O.__getitem__(s, a)

    def __setitem__(s, a, v):
        if a < hwaddr.SCREEN:
            s.romw += 1
        elif SCRATCH <= a < SCRATCH + SCRATCH_SIZE:
            s.ns.scratch[a - SCRATCH] = v
        else:
            s.ov[a] = v


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def alt_of(patch):
    alt = bytearray(0x4000)                     # not-address: size, mask or offset
    alt[:0x2000] = patch.altrom_low[1]
    alt[0x2000:0x4000] = patch.page             # not-address: size, mask or offset
    return alt


def _machine(Sim, mem, regs, ns, slot):
    from .simpool import machine
    sim = machine(Sim, mem, regs, slot)
    nm = hooklib.NextModel(sim, speed=ns.nr[7], t_line=228, lines=311)
    nm.attrs, nm.pattern, nm.nr = ns.attrs, ns.pattern, ns.nr
    return sim, nm


def _run(sim, stop, limit=40000): # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


# ---- the sprite layer and the XOR rule ----------------------------------------------------------------------------------

def line_addr(y):
    return hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2


def addr_xy(a):
    return (a & 31) * 8, (a >> 5 & 0xC0) | (a >> 8 & 7) | (a >> 2 & 0x38)


def ink_addrs(c8, y, rows):
    """{address: ink byte} an image of `rows` writes from byte column c8 at line y (the plotter's own address arithmetic)."""
    out = {}
    for r, v in enumerate(rows):
        if 0 <= y + r <= 191:
            for b in range(WIDTH):
                a = line_addr(y + r) + c8 + b
                out[a] = out.get(a, 0) ^ (v >> (16 - 8 * b) & 255)
    return out


def ink_pixels(c8, y, rows):
    """(pixels a sprite can show, pixels it cannot (past the right edge))."""
    ok, lost = set(), 0
    for r, v in enumerate(rows):
        for k in range(24):
            if v >> (23 - k) & 1 and 0 <= y + r <= 191:
                x = c8 * 8 + k
                if x < 256:
                    ok.add((x, y + r))
                else:
                    lost += 1
    return ok, lost


def sprite_pixels(ns, i):
    """-> (pixels, palette offset) of sprite i inside the 256 x 192 area, or None when it is not shown; a string = a malformed one."""
    a = ns.attrs[i]
    if not a[3] & 0x80:
        return None
    if not (a[3] & 0x40 and a[4] & 0x80):
        return 'not a 4 bit sprite with attribute 4'
    base = (a[3] & 0x3F) * 256 + (128 if a[4] & 0x40 else 0)
    x, y = a[0] + (a[2] & 1) * 256 - 32, a[1] + (a[4] & 1) * 256 - 32
    pix = set()
    for j in range(16):
        for k in range(16):
            b = ns.pattern[base + j * 8 + k // 2]
            n = b >> 4 if k % 2 == 0 else b & 15
            if n > 1:
                return 'pattern nibble above 1'
            if n and 0 <= x + k <= 255 and 0 <= y + j <= 191:
                pix.add((x + k, y + j))
    return pix, a[2] >> 4


def type_of(get, rec):
    """The figure type of a record (from the high byte of its graphic base) or None."""
    base = get(rec + BASEF) | get(rec + BASEF + 1) << 8
    t, r = divmod(base - GFX, TYPE_STEP)
    return t if r == 0 and 0 <= t < NTYPE else None


# ---- one hook event -----------------------------------------------------------------------------------------------------

class Model:
    """What the sprites should be by the XOR rule, written apart from the hooks: record -> (pixels, type)."""

    def __init__(self):
        self.live = {}
        self.fly = None

    def copy(self):
        q = Model()
        q.live, q.fly = dict(self.live), self.fly
        return q


def hook_event(patch, kind, get, R, ns, alt, Sim):
    """Run the displaced original and the patched hook from one state. kind: p plot entry, x plot tail, c pool clear, y room copy.
    -> list of failures (strings / tuples). The register set after both must be equal; memory writes outside the hooks' RAM too."""
    f = []
    sp0 = R[12]
    if kind == 'x':
        spv = get(SPSAVE) | get(SPSAVE + 1) << 8
        sp0 = spv                                   # the hook works below the stack the tail restores
        ret = get(spv) | get(spv + 1) << 8

        def stop(r):
            return r[24] == ret and r[12] == (spv + 2) & 0xFFFF
    else:
        end = {'p': PLOT + 4, 'c': CLEAR + 3, 'y': COPY + 6}[kind]

        def stop(r):
            return r[24] == end and (kind != 'c' or r[12] == sp0)
    o = _O(get)
    so, _ = _machine(Sim, o, list(R), ns.copy(), 'o')
    if not _run(so, stop):
        return ['original did not return']
    p = _P(get, alt, ns)
    Rp = list(R)
    Rp[24] = {'p': patch.syms['e_plot'], 'x': patch.syms['e_exit'], 'c': patch.syms['h_clear'], 'y': patch.syms['e_copy']}[kind]
    if kind == 'c':
        Rp[12] = (sp0 - 2) & 0xFFFF
        p[Rp[12]], p[Rp[12] + 1] = (CLEAR + 3) & 255, (CLEAR + 3) >> 8
    sp, nm = _machine(Sim, p, Rp, ns, 'p')
    low = [sp0]

    def watch(r):
        if r[12] < low[0] and sp0 - r[12] < 0x8000:     # not-address: size, mask or offset
            low[0] = r[12]
    t0 = nm.now()
    try:
        n, ops, mem = 0, sp.opcodes, sp.memory
        Rr = sp.registers
        while not stop(Rr):
            ops[mem[Rr[24]]]()
            watch(Rr)
            n += 1
            if n > 40000:                                  # not-address: size, mask or offset
                return ['patched did not return']
    except Exception as e:                                 # a model failure is a failure of the case
        return ['patched code raised %s' % str(e)[:80]]
    ns.pace[kind] += nm.now() - t0
    ns.pace[kind + '#'] += 1
    ro, rp = so.registers, sp.registers
    diff = [k for k in CMP if ro[k] != rp[k]]
    if diff:
        f.append(('registers differ', diff, [ro[k] for k in diff], [rp[k] for k in diff]))
    if p.romw:
        f.append(('patched code wrote ROM', p.romw))
    if sp0 - low[0] > MAX_SPRITE_CLEARANCE:
        f.append(('hook stack too deep', sp0 - low[0]))
    if ns.nr[7] != 0:
        f.append(('speed not restored', ns.nr[7]))
    md = [a for a in set(o.ov) | set(p.ov) if not 0 < (sp0 - a) & 0xFFFF <= MAX_SPRITE_CLEARANCE and o[a] != p[a]]
    if md:
        f.append(('memory differs', len(md), sorted(md)[:4]))
    return f


def check_layer(ns, model, f, where):
    """The sprite layer against the model: shown ids, their pixels, their palette offset."""
    shown = {}
    for i in range(128):
        sp_ = sprite_pixels(ns, i)
        if isinstance(sp_, str):
            f.append((where + ': sprite %d: %s' % (i, sp_),))
        elif sp_ is not None:
            shown[i] = sp_
    want = {NREC - 1 - k: v for k, v in model.live.items()}
    if model.fly is not None:
        want[NREC * 2 - 1 - model.fly[0]] = model.fly[1]
    if set(shown) != set(want):
        f.append((where + ': shown sprites differ from the model', sorted(set(shown) ^ set(want))))
    for i in set(shown) & set(want):
        if shown[i][0] != want[i][0]:
            f.append((where + ': sprite %d pixels differ' % i, len(shown[i][0] ^ want[i][0]), sorted(shown[i][0] ^ want[i][0])[:3]))
        elif shown[i][1] != want[i][1]:
            f.append((where + ': sprite %d colour is not its type\'s' % i, shown[i][1], want[i][1]))


def plot_state(get, R):
    """At the plotter entry: the record, the old and new images by the game's own data -> dict."""
    rec = R[6] << 8 | R[7]
    k, r = divmod(rec - POOL, REC_SIZE)
    erase = get(FLAG)
    d = {'rec': rec, 'k': k if r == 0 and 0 <= k < NREC else None, 'erase': erase, 'B': R[2], 'C': R[3]}
    old_ptr = get(rec + 8) | get(rec + 9) << 8
    d['old'] = (get(rec + 1) >> 3 & 31, 191 - get(rec), image_rows(get, old_ptr))
    t = type_of(get, rec)
    d['type'] = t
    if erase:
        d['new'] = (R[3] >> 3, 191 - R[2], [0] * ROWS)
    elif t is not None:
        base = get(rec + BASEF) | get(rec + BASEF + 1) << 8
        d['new'] = (R[3] >> 3, 191 - R[2], image_rows(get, base + SHIFT_STEP * (R[3] & 7)))
    else:
        d['new'] = None
    d['addrs'] = None
    return d


def entry_event(patch, get, R, ns, model, alt, Sim, c):
    f = hook_event(patch, 'p', get, R, ns, alt, Sim)
    st = plot_state(get, R)
    if st['k'] is None or st['new'] is None:
        f.append(('plot with an unknown record or type', st['rec'], st['type']))
        return f
    if ns.scratch[patch.syms['V_BAD'] - SCRATCH]:
        f.append(('entry hook could not place a plot',))
    addrs = {}
    for c8, y, rows in (st['old'], st['new']):
        for a, v in ink_addrs(c8, y, rows).items():
            addrs[a] = None
    st['addrs'] = {a: get(a) for a in addrs}
    px, lost = ink_pixels(*st['new'])
    st['pix'], st['lost'] = px, lost
    model.fly = None if st['erase'] else (st['k'], (px, st['type']))
    c['plots'] += 1
    c['erase plots'] += bool(st['erase'])
    model.cur = st
    check_layer(ns, model, f, 'plot entry')
    return f


def exit_event(patch, get, R, ns, model, alt, Sim, c):
    st = model.cur
    f = hook_event(patch, 'x', get, R, ns, alt, Sim)
    if st is None:
        return f + ['plot tail with no plot entry']
    # the game's own XOR rule: the bytes the plot changed equal old image XOR new image
    exp = {}
    for c8, y, rows in (st['old'], st['new']):
        for a, v in ink_addrs(c8, y, rows).items():
            exp[a] = exp.get(a, 0) ^ v
    for a, before in st['addrs'].items():
        got = (get(a) ^ before) & 255
        if a >= hwaddr.ATTR and got:
            f.append(('figure plot changed an attribute byte', a))
        elif a < hwaddr.ATTR and got != exp.get(a, 0):
            f.append(('the plot is not old XOR new', a, got, exp.get(a, 0)))
            break
    c['figure bytes compared'] += len(st['addrs'])
    c['ink pixels past the right edge'] += st['lost']
    model.fly = None
    if st['erase']:
        model.live.pop(st['k'], None)
    else:
        model.live[st['k']] = (st['pix'], st['type'])
        c['sprite pixels compared'] += len(st['pix'])
    model.cur = None
    check_layer(ns, model, f, 'plot tail')
    c['most sprites'] = max(c['most sprites'], len(model.live))
    return f


def hide_event(patch, kind, get, R, ns, model, alt, Sim, c):
    f = hook_event(patch, kind, get, R, ns, alt, Sim)
    model.live.clear()
    model.fly = None
    check_layer(ns, model, f, 'hide')
    c['room copies' if kind == 'y' else 'pool clears'] += 1
    return f


# ---- the replay -----------------------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original (C simulator); at every hook site run original and patched from the same state and compare.
    -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = alt_of(patch)
    Sim = _rw()
    ns = Ns(patch)
    model = Model()
    model.cur = None
    states = []
    hits = collections.Counter()
    st = {'frame': 0}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_pc(pc, sim):
        R, M = sim.registers, sim.memory
        hits[pc] += 1
        if pc in INTERIORS:
            return
        get = M.__getitem__
        kind = {PLOT: 'p', EXIT: 'x', CLEAR: 'c', COPY: 'y'}[pc]
        if collect and c['collected ' + kind] < collect:
            c['collected ' + kind] += 1
            states.append((kind, list(R), bytes(M[a] for a in range(65536)), ns.copy(), model.copy()))
        if kind == 'p':
            fl = entry_event(patch, get, list(R), ns, model, alt, Sim, c)
        elif kind == 'x':
            fl = exit_event(patch, get, list(R), ns, model, alt, Sim, c)
        else:
            fl = hide_event(patch, kind, get, list(R), ns, model, alt, Sim, c)
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    def frame_end(sim):
        st['frame'] += 1
    fc, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    for a, b in INTERIORS.items():
        if hits[a] > hits[b] + 1:
            c['jump into a patched instruction (%X)!' % a] += 1
    c['frames'] = fc
    c['sprites shown at the end'] = sum(1 for i in range(128) if ns.attrs[i][3] & 0x80)
    c['hooks never run'] = sum(1 for a in SITES_HOOK if not hits[a])
    for k in 'pxcy':
        if ns.pace[k + '#']:
            c['hook T/call %s' % k] = int(ns.pace[k] / ns.pace[k + '#'])
    c['hook T total'] = int(sum(v for k, v in ns.pace.items() if not k.endswith('#')))
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit cases and broken builds ------------------------------------------------------------------------------------------

def unit_plot(patch, mem, rec, B, C, erase, ns, model, alt, Sim, c):
    """One whole plot (entry hook, the game's own plotter, tail hook) on `mem`. -> failures."""
    R = [0] * 28
    R[12] = 0xFF00 # not-address: a free stack in the unit machine
    R[6], R[7], R[2], R[3] = rec >> 8, rec & 255, B, C
    R[24] = PLOT
    mem[FLAG] = 1 if erase else 0
    fl = entry_event(patch, mem.__getitem__, list(R), ns, model, alt, Sim, c)
    if fl:
        return fl
    o = _O(mem.__getitem__)
    so, _ = _machine(Sim, o, list(R), Ns(patch), 'o')
    o[0xFEFE], o[0xFEFF] = 0x34, 0x12 # not-address: a return address on the unit machine's own stack
    so.registers[12] = 0xFEFE # not-address: the unit machine's stack
    if not _run(so, lambda r: r[24] == EXIT, limit=60000): # not-address: instruction budget
        return ['original plot did not finish']
    for a, v in o.ov.items():
        mem[a] = v
    return exit_event(patch, mem.__getitem__, list(so.registers), ns, model, alt, Sim, c)


def unit_tests(patch, flat, neg=None):
    """Every pattern (type x shift) at edge and middle positions, several records, run through the real plotter; each followed
    by the record's erase plot; per type the pool clear and the room copy with sprites shown. -> Counter."""
    c = collections.Counter()
    alt = alt_of(patch)
    Sim = _rw()
    base = bytearray(65536)
    base[hwaddr.SCREEN:] = flat

    def note(fl, what):
        c['cases'] += 1
        if fl:
            c['unit FAIL!'] += 1
            if c['  example'] < 3:
                c['  example'] += 1
                c['  %s: %s' % (what, str(fl[0])[:150])] += 1
    for t in range(NTYPE):
        for s in range(8):
            for B, X in ((15, 0), (187, 240), (100, 40), (60, 120), (15, 232)):
                for rk in sorted({0, 4 + (t + s) % 6, 9}):
                    mem = bytearray(base)
                    ns, model = Ns(patch), Model()
                    recs = {}
                    for q in sorted({rk, (rk + 3) % NREC}):
                        rec = POOL + REC_SIZE * q
                        mem[rec:rec + REC_SIZE] = bytes(REC_SIZE)
                        mem[rec + BASEF], mem[rec + BASEF + 1] = (GFX + t * TYPE_STEP) & 255, (GFX + t * TYPE_STEP) >> 8
                        mem[rec + 8], mem[rec + 9] = BLANK & 255, BLANK >> 8
                        recs[q] = rec
                    C = (X & 0xF8) | s
                    for q, rec in recs.items():
                        note(unit_plot(patch, mem, rec, B, C, False, ns, model, alt, Sim, c), 'type %d shift %d B %d x %d rec %d' % (t, s, B, X, q))
                    if (B, X) == (100, 40):
                        for kind in 'cy':
                            R = [0] * 28
                            R[12] = 0xFF00 # not-address: a free stack in the unit machine
                            m2, n2 = model.copy(), ns.copy()
                            R[24] = CLEAR if kind == 'c' else COPY
                            note(hide_event(patch, kind, mem.__getitem__, R, n2, m2, alt, Sim, c), 'hide %s type %d' % (kind, t))
                    note(unit_plot(patch, mem, recs[rk], B, C, True, ns, model, alt, Sim, c), 'erase type %d shift %d B %d x %d' % (t, s, B, X))
    c['patterns covered'] = NTYPE * 8
    return c


def patched_rom(patch, off, new):
    """A copy of the patch whose hook code has the bytes at rom offset `off` replaced."""
    import copy
    q = copy.copy(patch)
    page = bytearray(patch.page)
    page[off - 0x2000:off - 0x2000 + len(new)] = new
    q.page = bytes(page)
    return q


def negative_patches(patch):
    """The broken builds: [(name, patch)]. Each must be caught by the replay or the unit cases."""
    s = patch.syms
    code = patch.rom_code
    out = []

    def find(sym, pattern, new, skip=0):
        a = s[sym] - ROM_ORG
        i = code.index(pattern, a) if skip == 0 else code.index(pattern, code.index(pattern, a) + 1)
        return patched_rom(patch, ROM_ORG + i, new)
    out.append(('pool clear does not hide', patched_rom(patch, s['h_clear'], b'\x00\x00\x00')))
    out.append(('room copy does not hide', patched_rom(patch, s['e_copy'] + 6, b'\x00\x00\x00')))
    out.append(('wrong pattern index (shift mask 3)', find('e_plot', b'\xE6\x07', b'\xE6\x03')))
    out.append(('wrong y (one line off)', find('e_plot', b'\x3E\xDF', b'\x3E\xDE')))
    out.append(('wrong x (window offset left out)', find('e_plot', b'\xE6\x0F', b'\xE6\x00')))
    out.append(('pending image never committed', patched_rom(patch, s['e_exit'] + 4, b'\xC9')))
    out.append(('erase plot does not hide', find('e_plot', b'\x3E\x02', b'\x3E\x00')))
    out.append(('wrong colour (palette offset dropped)', find('e_plot', b'\xE6\xF0', b'\xE6\x00')))
    return out


def negative_real(patch, rzx_path, stop=2500):
    out = []
    for name, q in negative_patches(patch):
        cc, _ = verify(q, rzx_path, stop=stop)
        out.append((name, sum(v for k, v in cc.items() if k.endswith('!'))))
    return out


def negative_unit(patch, flat):
    out = []
    for name, q in negative_patches(patch):
        u = unit_tests(q, flat)
        out.append((name, u['unit FAIL!']))
    return out


# ---- boot check and the whole run ---------------------------------------------------------------------------------------

def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and tail, with and without NEXLOAD: every register and every RAM byte 0x4000-0xFFFF is the
    snapshot's own (patched sites and hook RAM included) except the start-up tail's own bytes at start.tail."""
    import copy
    from . import z80tonex as zt, nextboot
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        p = copy.deepcopy(patch)
        p.apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26]}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1}
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = s.banks[5] + s.banks[2] + s.banks[0]
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN] and not TAIL <= a < TAIL + patch.max_tail]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


def auto(a, z80, name, out, say):
    from . import runchecks, z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (XOR plots for figures -> sprites over the unchanged screen; beams, scenery, panel and text stay on the ULA)' % ENGINE)
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = PlainPatch()
    zt.convert(z80, plain, TAIL, True, quiet=True, patch=pp)
    bad = boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, TAIL, True, quiet=True, patch=patch)
    bad2 = boot_check(spr, z80, patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    ok = not bad and not bad2
    flat = flat_of(zt.Z80Snapshot(z80))
    u = unit_tests(patch, flat)
    uf = {k: v for k, v in u.items() if k.endswith('!')}
    ok = ok and not uf
    say('Unit      : %d cases, %d patterns -> %s' % (u['cases'], u['patterns covered'], 'PASS' if not uf else 'FAIL %s' % uf))
    for k in u:
        if k.startswith('  '):
            say('            %s' % k.strip())
    outcomes = {}
    for n, k in negative_unit(patch, flat):
        outcomes['unit cases: %s' % n] = bool(k)
    say('Negative  : unit cases %d of %d detected %s' % (sum(outcomes.values()), len(outcomes), [n for n, v in outcomes.items() if not v]))
    for r in list(a.rzx or []):
        cc, ex = verify(patch, r, stop=getattr(a, 'quick', None))
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails
        say('Verify    : %s  %d frames; plots %d (erase %d), pool clears %d, room copies %d; %d figure bytes and %d sprite pixels compared; '
            'most sprites %d; sprites still shown at the end %d; ink pixels past the right edge %d; hook time %d T -> %s' % (
                os.path.basename(r), cc['frames'], cc['plots'], cc['erase plots'], cc['pool clears'], cc['room copies'],
                cc['figure bytes compared'], cc['sprite pixels compared'], cc['most sprites'], cc['sprites shown at the end'], cc['ink pixels past the right edge'],
                cc['hook T total'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            hook T per call: %s' % {k[-1]: v for k, v in cc.items() if k.startswith('hook T/call')})
        nr = negative_real(patch, r, stop=min(getattr(a, 'quick', None) or 2500, 2500))
        for n, k in nr:
            outcomes['real recording: %s' % n] = bool(k)
            say('            real recording, %s: %d failures' % (n, k))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
