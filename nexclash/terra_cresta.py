"""Terra Cresta (Imagine, 1986, 128K) engine 'terra_cresta': the frame's figures as hardware sprites lying on their own
pixels. Facts and design: games/terra_cresta.md; hooks: asm/terra_cresta_hooks.asm; sites: docs/sites/terra_cresta.json
(card patch.display-atomic-switch).

Each game frame the view is copied to the shown screen, then the figures are drawn straight onto it with interrupts off:
a masked AND/OR plotter (3 bytes x 16 lines from a pre-shifted (mask, graphic) stream) and an OR plotter (2 bytes x 6
lines). The game's memory and screen stay the original's. The build records each figure at its plotter (e_plot at the
masked plotter's entry, e_orp after the OR plotter's CALL 0xA020) and, in place of the frame's last drawing call (the
side bar), runs that call and then shows every recorded figure as 16 x 16 8-bit sprites in one burst: solid inside the
mask (graphic pixels in the ink of the screen cell under the figure, the mask's hole in the cell's paper), the OR figure solid over
each line's ink span. Shots (0xA4B5), scenery, HUD and side bar stay on the ULA. The game never writes 0x7FFD in play
and runs no ROM code: the hooks sit in alt ROM image 1 and map their state page at slot 0 while they run. The engine
brings its own verify and boot check (the generic ones are 48K only).
"""
import collections
import hashlib
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, visiblecheck

ENGINE = 'terra_cresta'
T = sitetable.load(ENGINE)
S = T.site
# R left out (PLAYBOOK 6 exception, games/terra_cresta.md "R"): the game sets R with LD R,A at 0x935F after every hook
# site and before its only R read (LD A,R at 0xA94F); no hook keeps R.
CMP = [i for i in hooklib.CMP_R if i != 15]

PLOT, BODY = S('plotter.entry'), S('local.plot.body')
ORP = S('local.orplot.after_call')
COMMIT, SIDEBAR = S('local.frame.commit'), S('local.sidebar.entry')
TYPES, SHIFTS, NARROW = S('local.plot.types'), S('local.plot.shifts'), S('local.plot.type2_shifts')
OR_STREAM = S('local.orplot.stream')
TAIL = S('start.tail')
ROM_ORG = 0x2800                        # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their 16K bank
STATE = 21                              # not-address: z80tonex.STUB_PAGE_HI, the hooks' state page (asm STATE)
V_N, V_OLD, V_BAD = 4, 5, 7             # not-address: state page offsets (asm V_N, V_OLD, V_BAD)
TRANSP = 0xE3                           # not-address: sprite transparency index (asm TRANSP)
OR_YMAX, OR_XMIN = 184, 104             # not-address: the OR plotter's clip (asm OR_YMAX, OR_XMIN)
BANK_N = hwaddr.BANK_SIZE
MAX_CLEARANCE = 64                      # not-address: stack bytes below SP a hook may leave different
SITES_HOOK = {PLOT: 3, ORP: 3, COMMIT: 3}       # not-address: bytes of game code each hook's JP / CALL covers
INTERIORS = {a + k: a for a, n in SITES_HOOK.items() for k in range(1, n)}
PCS = set(SITES_HOOK) | set(INTERIORS)
COLOURS = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)   # asm colours


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 64K view the sites table reads (the converter's snapshot carries no machine field)."""
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(hwaddr.SCREEN) + bytes(flat)


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


def is_terra_cresta(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'port7ffd', 0) & 7:
            return False
        snap = _View(flat_of(snap))
    return T.accepts(snap)


class Patch:
    name = 'Terra Cresta: plotter figures -> hardware sprites on their own pixels (alt ROM hooks, state page at slot 0)'

    def __init__(self, hooks=True, rom_code=None):
        self.hooks = hooks
        self.prof = load_profile() if hooks else None
        self.rom_code = (rom_code or bytes.fromhex(self.prof['hooks']['rom'])) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in self.prof['hooks']['syms'].items()} if hooks else {}
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) if hooks else b''
        self.setup_call = self.syms['setup'] if hooks else None
        self.hook_page_data = bytes(0x200) if hooks else b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True         # the game reads 125 bytes of 0x5B00-0x5BFF (survey)
        self.tail_addr = TAIL
        self.max_tail = 0x80                    # not-address: the tail place's size (survey: 128 bytes unused)
        if ROM_ORG + len(self.rom_code) > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.altrom = (0x2000, 0x4000)          # not-address: size, mask or offset
        from skoolkit import ROM128
        rom = open(ROM128[1], 'rb').read()
        page = bytearray(rom[0x2000:0x4000])    # not-address: size, mask or offset
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.altrom_low = (ALT_PAGE + 1, rom[:8192])
        self.slot1 = (ALT_PAGE, ROM_ORG + len(self.rom_code))
        self.sites = []
        self.extra_banks = {}

    def hook_sites(self, ram):
        s = self.syms
        j = lambda op, t: bytes([op]) + t.to_bytes(2, 'little')
        want = [(PLOT, j(0xC3, s['e_plot'])), (ORP, j(0xC3, s['e_orp'])), (COMMIT, j(0xC3, s['e_commit']))]
        return [(a, bytes(ram[a - BANK_N:a - BANK_N + len(n)]), n) for a, n in want]

    def apply(self, snap):
        if snap.is128 and snap.port7ffd & 7:
            raise ValueError('Terra Cresta entry must have bank 0 paged at C000')
        ram = bytearray(flat_of(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Terra Cresta dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        if self.hooks:
            self.sites = self.hook_sites(ram)
            for a, old, new in self.sites:
                ram[a - BANK_N:a - BANK_N + len(new)] = new
            snap.banks[5] = bytes(ram[:BANK_N])
            snap.banks[2] = bytes(ram[BANK_N:2 * BANK_N])
            snap.banks[0] = bytes(ram[2 * BANK_N:])
        # both builds: the alt ROM image is Sinclair's ROM 1 (+ the hooks): the start JR at 0xFFFF reads its offset from
        # 0x0000, so a plain build with the alt ROM on and its pages left empty jumped into zeros (B2 look)
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]


class PlainPatch(Patch):
    name = 'Terra Cresta plain conversion'

    def __init__(self):
        Patch.__init__(self, hooks=False)


# ---- machines for one hook event ---------------------------------------------------------------------------------------

def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def alt_of(patch):
    alt = bytearray(0x4000)                     # not-address: size, mask or offset
    alt[:0x2000] = patch.altrom_low[1]
    alt[0x2000:0x4000] = patch.page             # not-address: size, mask or offset
    return alt


class Ns:
    """The Next side that lasts from event to event: sprite attributes, pattern RAM, NextReg 7, the state page."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(16384)         # not-address: size, mask or offset
        self.nr = {7: 0}
        self.state = bytearray(8192)
        self.state[:len(patch.hook_page_data)] = patch.hook_page_data
        self.pace = collections.Counter()

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs = [list(a) for a in self.attrs]
        q.pattern, q.nr, q.state = bytearray(self.pattern), dict(self.nr), bytearray(self.state)
        q.pace = collections.Counter()
        return q


class _Nm(hooklib.NextModel):
    """NextModel plus MMU 0: NextReg 0x50 = STATE maps the state page over 0x0000-0x1FFF, 0xFF gives the alt ROM back."""

    def __init__(self, sim, ns, alt, **kw):
        self.ns, self.alt, self.mapped, self.badmap = ns, alt, False, 0
        hooklib.NextModel.__init__(self, sim, **kw)

    def nextreg(self, reg, v):
        m = self.sim.memory
        if reg == 0x50:
            if v == STATE and not self.mapped:
                m[0:0x2000] = self.ns.state
                self.mapped = True
            elif v == 0xFF and self.mapped:
                self.ns.state[:] = m[0:0x2000]
                m[0:0x2000] = self.alt[:0x2000]
                self.mapped = False
            else:
                self.badmap += 1
        hooklib.NextModel.nextreg(self, reg, v)


def flat64(M):
    """The 64K address space of the replay's paging memory (4 slots)."""
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


def patched_mem(patch, mem, alt):
    p = bytearray(mem)
    p[0:hwaddr.SCREEN] = alt
    for a, old, new in patch.sites:
        p[a:a + len(new)] = new
    return p


def _run(sim, stop, limit=2000000):   # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def return_point(kind, mem, R):
    """(PC, SP) where the original meets the patched build again: the plotter's caller, or past the commit's CALL."""
    sp0 = R[12]
    if kind == 'c':
        return COMMIT + 3, sp0
    deep = 4 if kind == 'o' else 0             # the OR plotter pushed BC and HL before its CALL 0xA020
    a = (sp0 + deep) & 0xFFFF
    return mem[a] | mem[(a + 1) & 0xFFFF] << 8, (a + 2) & 0xFFFF


def hook_event(patch, kind, mem, R, ns, alt, Sim, speed=0):
    """Run the original and the patched game from one state to the return point. kind 'p' masked plot, 'o' OR plot,
    'c' commit. -> (failures, original memory after, patched memory after, NextModel)."""
    from .simpool import machine
    f = []
    sp0 = R[12]
    ret, sp_ret = return_point(kind, mem, R)

    def stop(r):
        return r[24] == ret and r[12] == sp_ret
    o = bytearray(mem)
    so = machine(Sim, o, list(R), 'o', copy=True)
    if not _run(so, stop):
        return ['original did not return'], None, None, None
    oa = bytes(so.memory)
    t_orig = so.registers[25] - R[25]
    pb = patched_mem(patch, mem, alt)
    sp = machine(Sim, pb, list(R), 'p', copy=True)
    ns.nr[7] = speed
    nm = _Nm(sp, ns, alt, speed=speed, t_line=228, lines=311)
    nm.attrs, nm.pattern, nm.nr = ns.attrs, ns.pattern, ns.nr
    low = [sp0]
    t0 = nm.now()
    try:
        n, ops, m, Rr = 0, sp.opcodes, sp.memory, sp.registers
        while not stop(Rr):
            ops[m[Rr[24]]]()
            if Rr[12] < low[0] and sp0 - Rr[12] < 0x8000:      # not-address: size, mask or offset
                low[0] = Rr[12]
            n += 1
            if n > 2000000:                                    # not-address: instruction budget
                return ['patched did not return'], None, None, None
    except Exception as e:                                     # a model failure is a failure of the case
        return ['patched code raised %s' % str(e)[:80]], None, None, None
    ns.pace[kind] += nm.now() - t0
    ns.pace[kind + '#'] += 1
    ns.pace[kind + 'o'] += t_orig
    ro, rp = so.registers, sp.registers
    diff = [k for k in CMP if ro[k] != rp[k]]
    if diff:
        f.append(('registers differ', diff, [ro[k] for k in diff], [rp[k] for k in diff]))
    if nm.mapped or nm.badmap:
        f.append(('state page left mapped or a stray MMU 0 write', nm.mapped, nm.badmap))
    if sp0 - low[0] > MAX_CLEARANCE:
        f.append(('hook stack too deep', sp0 - low[0]))
    if ns.nr[7] != speed:
        f.append(('speed not restored', ns.nr[7], speed))
    if nm.c.get('upload into a shown pattern!'):
        f.append(('upload into a shown pattern', nm.c['upload into a shown pattern!']))
    pa = bytes(sp.memory)
    md = [a for a in _diffs(oa, pa, hwaddr.SCREEN)
          if not 0 < (sp0 - a) & 0xFFFF <= MAX_CLEARANCE and a not in SITE_BYTES]
    if md:
        f.append(('memory differs', len(md), ['%04X' % a for a in md[:4]]))
    if ns.state[V_BAD]:
        f.append(('records or tiles dropped', ns.state[V_BAD]))
    return f, oa, pa, nm


SITE_BYTES = set()


def _diffs(x, y, lo, step=256):
    out = []
    for b in range(lo, 0x10000, step):
        e = min(b + step, 0x10000)
        if x[b:e] != y[b:e]:
            out += [a for a in range(b, e) if x[a] != y[a]]
    return out


# ---- the figures the original draws, from its own tables ------------------------------------------------------------

def _inpage(a, d):
    """a + d inside a's 256-byte page (the plotter steps with INC L / ADD A,n into L)."""
    return (a & 0xFF00) | ((a + d) & 0xFF)       # not-address: page mask


def plot_record(kind, mem, R):
    """At a plotter site: (kind 0 masked / 1 OR, x, y, stream) of the figure the game draws there, or None."""
    if kind == 'p':
        hl = R[6] << 8 | R[7]
        t = mem[hl]
        if t & 0x80:
            return None
        t &= 63
        x, y = mem[_inpage(hl, 1)], mem[_inpage(hl, 2)]
        sh = SHIFTS
        if t == 2:
            x, sh = (x - 4) & 0xFF, NARROW
        w = lambda a: mem[a] | mem[_inpage(a, 1)] << 8
        off = w(_inpage(TYPES, 2 * t))
        base = w(_inpage(sh, x & 6))
        return 0, x, y, (base + off) & 0xFFFF
    y, x = R[4] & 0xFE, R[5]
    if y >= OR_YMAX or x < OR_XMIN:
        return None
    return 1, x, y, OR_STREAM + 8 * (x & 6)


VIEW = (14, 29, 22)        # not-address: the view's first and last character column, last row (the sprite clip window)


def _cell(x, y):
    """The attribute offset of the cell at the figure's middle (x + 8, y + 4), held inside the view (hook fcol)."""
    c1, c2, r2 = VIEW
    return min((y + 4) >> 3, r2) * 32 + max(c1, min(c2, min(x + 8, 255) >> 3))


def _in_view(px, py):
    """The sprite clip window: the view only (its margins and the bottom row are black on black)."""
    return VIEW[0] * 8 <= px < (VIEW[1] + 1) * 8 and 0 <= py < (VIEW[2] + 1) * 8


def _enclosed(rows):
    """Hook encl: a pixel that is not the figure's own (graphic, or mask bit clear) with own pixels to its left and right
    in its row and above and below in its column gets its mask bit cleared (the paper: solid, never see-through)."""
    w = 8 * len(rows[0])
    own = []
    for row in rows:
        v = 0
        for mk, g in row:
            v = v << 8 | ((g | ~mk) & 255)
        own.append(v)
    out = []
    for j, row in enumerate(rows):
        v = own[j]
        span = 0
        if v:
            span = ((1 << v.bit_length()) - 1) & ~((v & -v) - 1)
        up = dn = 0
        for u in own[:j]:
            up |= u
        for u in own[j + 1:]:
            dn |= u
        e = ~v & span & up & dn & ((1 << w) - 1)
        out.append([(mk & ~(e >> (w - 8 - 8 * k)) & 255, g) for k, (mk, g) in enumerate(row)])
    return out


def figure_pixels(mem, recs):
    """{(x, line): RRRGGGBB} of the solid figures, later records over earlier ones (the plot order)."""
    out = {}
    for kind, x, y, s in recs:
        a = mem[hwaddr.ATTR + _cell(x, y)]
        col = COLOURS[(a & 7) | (8 if a & 64 else 0)]
        pap = COLOURS[(a >> 3 & 7) | (8 if a & 64 else 0)]
        rows = []
        if kind == 0:
            for j in range(16):
                i, odd = j >> 1, j & 1
                row = []
                for k in range(3):
                    p = i * 6 + (3 + 2 - k if odd else k)
                    row.append((mem[(s + 2 * p) & 0xFFFF], mem[(s + 2 * p + 1) & 0xFFFF]))
                rows.append(row)
        else:
            for j in range(6):
                i = j >> 1
                if j & 1:
                    g0, g1 = mem[(s + 4 * i + 3) & 0xFFFF], mem[(s + 4 * i + 2) & 0xFFFF]
                else:
                    g0, g1 = mem[(s + 4 * i) & 0xFFFF], mem[(s + 4 * i + 1) & 0xFFFF]
                v = g0 << 8 | g1
                hull = 0
                if v:
                    hi = v.bit_length() - 1
                    lo = (v & -v).bit_length() - 1
                    hull = ((1 << (hi + 1)) - 1) & ~((1 << lo) - 1)
                m = ~hull & 0xFFFF
                rows.append([(m >> 8, g0), (m & 255, g1)])
        rows = _enclosed(rows)
        for j, row in enumerate(rows):
            py = y + j
            for k, (mk, g) in enumerate(row):
                for b in range(8):
                    bit = 0x80 >> b
                    px = (x & 0xF8) + 8 * k + b
                    if not _in_view(px, py):
                        continue
                    if g & bit:
                        out[(px, py)] = col
                    elif not mk & bit:
                        out[(px, py)] = pap
    return out


def sprite_pixels(ns):
    """{(x, line): pattern byte} the visible sprites show on the 256 x 192 screen, higher sprite numbers on top."""
    out = {}
    for a in ns.attrs:
        if not a[3] & 0x80:
            continue
        X, Y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        base = (a[3] & 63) * 256
        for j in range(16):
            for i in range(16):
                v = ns.pattern[(base + j * 16 + i) & 0x3FFF]
                px, py = X - 32 + i, Y - 32 + j
                if v != TRANSP and _in_view(px, py):
                    out[(px, py)] = v
    return out


def _pix_diff(want, got):
    keys = set(want) | set(got)
    return sum(1 for k in keys if want.get(k) != got.get(k)), len(keys)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original (C simulator); at every hook site run original and patched from the same state and compare
    registers (R left out, see CMP), memory and, at each commit, the sprite pixels and colours against the figures the
    original plotted since the last commit. -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = alt_of(patch)
    Sim = _rw()
    ns = Ns(patch)
    SITE_BYTES.clear()
    for a, old, new in patch.sites:
        SITE_BYTES.update(range(a, a + len(new)))
    states, recs = [], []
    vis_cells = collections.Counter()
    hits = collections.Counter()
    st = {'frame': 0}
    KIND = {PLOT: 'p', ORP: 'o', COMMIT: 'c'}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_pc(pc, sim):
        hits[pc] += 1
        if pc in INTERIORS:
            return
        R = list(sim.registers)
        mem = flat64(sim.memory)
        kind = KIND[pc]
        if collect and c['collected ' + kind] < collect:
            c['collected ' + kind] += 1
            states.append((kind, R, bytes(mem), ns.copy(), list(recs)))
        if kind in 'po':
            r = plot_record(kind, mem, R)
            if r:
                recs.append(r)
                c['plots'] += 1
        t_b = ns.pace[kind] - ns.pace[kind + 'o']
        fl, oa, pa, nm = hook_event(patch, kind, mem, R, ns, alt, Sim)
        fr['T'] += ns.pace[kind] - ns.pace[kind + 'o'] - t_b
        fr[kind] += 1
        if oa is not None:
            A = hwaddr.ATTR
            c['visible colour cells the original plot wrote'] += sum(1 for k in range(hwaddr.ATTR_SIZE) if oa[A + k] != mem[A + k]) if kind in 'po' else 0
            c['visible colour cells a converted hook wrote (figure colour)'] += sum(1 for k in range(hwaddr.ATTR_SIZE) if pa[A + k] != oa[A + k])
        if kind == 'c':
            c['commits'] += 1
            if not fl:
                want, got = figure_pixels(oa, recs), sprite_pixels(ns)
                bad, n = _pix_diff(want, got)
                c['sprite pixels compared'] += n
                c['most sprites'] = max(c['most sprites'], sum(1 for a in ns.attrs if a[3] & 0x80))
                if bad:
                    fl.append(('sprite pixels or colours differ from the figures', bad, n))
                for r in recs:
                    vis_cells.update(set(((L >> 3) * 32 + (X >> 3)) for X, L in figure_pixels(oa, [r])))
            fr['bytes'] += 256 * sum(1 for a in ns.attrs if a[3] & 0x80)
            del recs[:]
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    fr = collections.Counter()
    pace = collections.defaultdict(list)

    def frame_end(sim):
        st['frame'] += 1
        for k in ('T', 'p', 'o', 'c', 'bytes'):
            pace[k].append(fr[k])
        fr.clear()
    fc, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    for a, b in INTERIORS.items():
        if hits[a] > hits[b] + 1:
            c['jump into a patched instruction (%X)!' % a] += 1
    c['frames'] = fc
    c['visible colour cells checked'] = sum(vis_cells.values())
    c['hooks never run'] = sum(1 for a in SITES_HOOK if not hits[a])
    for k in 'poc':
        if ns.pace[k + '#']:
            c['hook T/call %s' % k] = int(ns.pace[k] / ns.pace[k + '#'])
            c['extra T/call %s' % k] = int((ns.pace[k] - ns.pace[k + 'o']) / ns.pace[k + '#'])
            c['calls a frame worst %s' % k] = max(pace[k])
    if pace['T']:
        n = len(pace['T'])
        c['extra T a frame mean'] = int(sum(pace['T']) / n)
        c['extra T a frame worst'] = max(pace['T'])
        c['pattern bytes a frame mean'] = int(sum(pace['bytes']) / n)
        c['pattern bytes a frame worst'] = max(pace['bytes'])
    c['hook T total'] = int(sum(v for k, v in ns.pace.items() if not k.endswith('#') and not k.endswith('o')))
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit cases and broken builds ------------------------------------------------------------------------------------------

def unit_tests(patch, states, neg=None):
    """Every collected state again at the four speeds (speed given back, registers, memory, pixels at commits)."""
    c = collections.Counter()
    alt = alt_of(patch)
    Sim = _rw()
    SITE_BYTES.clear()
    for a, old, new in patch.sites:
        SITE_BYTES.update(range(a, a + len(new)))
    for kind, R, mem, ns0, recs in states:
        for speed in hooklib.CLOCKS:
            ns = ns0.copy()
            fl, oa, pa, nm = hook_event(patch, kind, bytearray(mem), R, ns, alt, Sim, speed=speed)
            c['cases'] += 1
            if kind == 'c' and not fl and _pix_diff(figure_pixels(oa, recs), sprite_pixels(ns))[0]:
                fl.append('sprite pixels differ from the figures')
            for k in fl:
                c['%s at speed %d: %s!' % (kind, speed, k[0] if isinstance(k, tuple) else k)] += 1
    return c


NEGATIVES = ('sprites never shown', 'mask hole see-through', 'speed left at 28 MHz')


def _rom_with(patch, old, new, count=1):
    code = patch.rom_code
    if code.count(old) != count:
        raise ValueError('negative control: %s found %d times, expected %d' % (old.hex(), code.count(old), count))
    return code.replace(old, new)


def negative_patches(patch):
    out = []
    for n in NEGATIVES:
        if n == 'sprites never shown':
            p = Patch(rom_code=_rom_with(patch, b'\xF6\xC0', b'\xF6\x40'))
        elif n == 'mask hole see-through':
            p = Patch(rom_code=_rom_with(patch, b'\x3E\xE3\x38\x0A\x3A\x0C\x00', b'\x3E\xE3\x38\x0A\x3E\xE3\x00'))
        else:
            p = Patch(rom_code=_rom_with(patch, b'\xED\x92\x07', b'\x00\x00\x00', 3))
        out.append((n, p))
    return out


def _applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(z80))
    return p


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and tail, with and without NEXLOAD: every register and every RAM byte 0x4000-0xFFFF is the
    snapshot's own (patched sites included) except the start-up tail's bytes."""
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


VIS_METHOD = ('attribute bytes each plot and commit event writes, original and hook build, at every event of the replay; '
              'cells checked = the screen cells each committed figure\'s pixels show in')
VIS_ZERO = ('the plotters 0xA2FE and 0x9FC5 write pixels only and no figure routine writes an attribute: a figure takes the '
            'ink of the view section it is in (0x9BD4), so no cell ever holds a figure colour')


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (plotter figures -> sprites on their own pixels; shots, scenery, HUD and side bar stay on the ULA)' % ENGINE)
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
    outcomes = {}
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        cc, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails and cc['commits'] > 0
        say('Verify    : %s  %d frames; plots %d, commits %d; %d sprite pixels compared; most sprites %d; hook T total %d -> %s' % (
            os.path.basename(r), cc['frames'], cc['plots'], cc['commits'], cc['sprite pixels compared'], cc['most sprites'],
            cc['hook T total'], 'IDENTICAL' if not fails and cc['commits'] else 'FAILED %s' % (fails or 'no commit reached')))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            hook T per call: %s; extra over the original: %s; worst calls a frame: %s' % (
            {k[-1]: v for k, v in cc.items() if k.startswith('hook T/call')},
            {k[-1]: v for k, v in cc.items() if k.startswith('extra T/call')},
            {k[-1]: v for k, v in cc.items() if k.startswith('calls a frame worst')}))
        say('            extra T a frame: mean %d, worst %d (of %d T a 128K frame); pattern bytes a frame: mean %d, worst %d' % (
            cc['extra T a frame mean'], cc['extra T a frame worst'], 70908, cc['pattern bytes a frame mean'],
            cc['pattern bytes a frame worst']))
        vis = (cc['visible colour cells checked'], cc['visible colour cells a converted hook wrote (figure colour)'],
               cc['visible colour cells the original plot wrote'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, vis[0], vis[1], vis[2], '' if vis[2] else VIS_ZERO)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d (%s)' % (
            VIS_METHOD, vis[0], vis[1], vis[2], VIS_ZERO if not vis[2] else 'figure-coloured cells'))
        u = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf and u['cases'] > 0
        say('Unit      : %d cases (collected states x 4 speeds) -> %s' % (u['cases'], 'PASS' if not uf else 'FAIL %s' % uf))
        for n, p in negative_patches(patch):
            _applied(p, z80)
            nc, _ = verify(p, r, stop=min(quick or 2000, 2000))
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            got = bool(k) if nc['commits'] or nc['plots'] else None
            outcomes[n] = True if outcomes.get(n) or got else got if outcomes.get(n) is None else outcomes[n]
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED' if outcomes[n] is not None else 'never reached'))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
