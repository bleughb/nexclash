"""Preliminary Monty (Zhiglov, 2009, 128K) engine 'preliminary_monty': the masked plotter's figures (Monty, enemies) as
solid hardware sprites on their own pixels, committed at the game's double-buffer flip. Facts and design:
games/preliminary_monty.md; hooks: asm/preliminary_monty_hooks.asm; sites: docs/sites/preliminary_monty.json (card
patch.display-atomic-switch).

The game draws every figure into the back screen with one masked AND/OR plotter (3 bytes x B lines, mask/graphic pairs),
entered only by JP at two places (Monty, enemies), then shows that screen with OUT 7FFD at the flip. The build replaces
the two JPs: the hook lists the figure as 16 x 16 8-bit sprites (graphic bit = ink, cleared mask bit = paper, else
transparent; ink and paper of the cell at the figure's middle) into the pattern half no sprite shows, then runs the
plotter as the original. The flip hook does the game's OUT, then commits the list (hlib_commit). Both screens and all of
the game's memory stay the original's. Hooks in alt ROM image 1 (the game always pages ROM 1, never runs ROM code); the
state page at slot 4 while a hook runs (the IM 2 handler never touches slot 4, so interrupts stay as the game has them).
"""
import collections
import copy
import hashlib
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, visiblecheck

ENGINE = 'preliminary_monty'
T = sitetable.load(ENGINE)
S = T.site
CMP = list(hooklib.CMP_R)               # R included: the game reads R (LD A,R at 0x68DD)

MONTY, ENEMY, FLIP = S('local.plot_monty'), S('local.plot_enemy'), S('local.flip_out')
PLOT = S('plotter.entry')
ROWS = S('local.row_table')
TAIL = S('start.tail')
FLIP_BACK = FLIP + 5                    # not-address: past the displaced LD BC,nn / OUT (C),A
ROM_ORG = 0x2800                        # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their 16K bank
STATE = 21                              # not-address: z80tonex.STUB_PAGE_HI, the hooks' state page (asm STATE)
GAMEPG = 4                              # not-address: the game's 8K page at slot 4 (asm GAMEPG)
SLOT4 = 0x8000                          # not-address: slot 4, where the hooks map the state page (asm SBASE)
SLOT_N = 0x2000                         # not-address: an 8K slot's size
NR_MMU4 = hwaddr.NR_MMU0 + 4 * hwaddr.NR_MMU_STEP
V_N, V_BAD = 6, 7                       # not-address: state page offsets (asm V_N, V_BAD)
EXPG, EXPM, EXPZ = 0x400, 0x800, 0xC00  # not-address: state page tables (asm EXPG_HI, EXPM_HI, EXPZ_HI)
DELTA_P = 119                           # not-address: asm DELTA_P (the R negative control changes it)
BANK_N = hwaddr.BANK_SIZE
MAX_CLEARANCE = 64                      # not-address: stack bytes below SP a hook may leave different
SITES_HOOK = {MONTY: 3, ENEMY: 3, FLIP: 3}   # not-address: bytes of game code each hook's JP covers
INTERIORS = {a + k: a for a, n in SITES_HOOK.items() for k in range(1, n)}
PCS = set(SITES_HOOK) | set(INTERIORS)
KIND = {MONTY: 'p', ENEMY: 'p', FLIP: 'f'}
BANK_OF = {MONTY: T.bank('local.plot_monty'), ENEMY: T.bank('local.plot_enemy')}
C000_BANK = 7                           # not-address: the bank the game keeps at 0xC000 (its code at 0xE000+)


def load_profile():
    return enginekit.load_profile(ENGINE)


def state_tables():
    """The state page's start: variables, then EXPG (graphic byte -> 4 bytes, nibble 1 where a bit is set), EXPM (mask
    byte -> 4 bytes, nibble 2 where a bit is clear: the black paper) and EXPZ (zeros), 1K each, 4 bytes a value."""
    page = bytearray(EXPZ + 1024)
    for v in range(256):
        for k in range(4):
            hi, lo = v >> (7 - 2 * k) & 1, v >> (6 - 2 * k) & 1
            page[EXPG + 4 * v + k] = hi << 4 | lo
            page[EXPM + 4 * v + k] = (0 if hi else 2) << 4 | (0 if lo else 2)
    return bytes(page)


def _bank_slots():
    """64K address -> (bank, offset) for the game's fixed layout: banks 5, 2 and 7."""
    return ((5, 0), (2, BANK_N), (C000_BANK, 2 * BANK_N))


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[C000_BANK])


def is_preliminary_monty(snap):
    return T.accepts(snap)


class Patch:
    name = 'Preliminary Monty: plotter figures -> solid sprites committed at the flip (alt ROM hooks, state page at slot 4)'

    def __init__(self, hooks=True, rom_code=None):
        self.hooks = hooks
        self.prof = load_profile() if hooks else None
        self.rom_code = (rom_code or bytes.fromhex(self.prof['hooks']['rom'])) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in self.prof['hooks']['syms'].items()} if hooks else {}
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) if hooks else b''
        self.setup_call = self.syms['setup'] if hooks else None
        self.hook_page_data = state_tables() if hooks else b''
        self.uses_printer_buffer = False
        self.tail_addr = TAIL
        self.max_tail = 0x100                   # not-address: the printer buffer the tail may use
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
        self.altrom_low = (ALT_PAGE + 1, rom[:SLOT_N])
        self.sites = []
        self.extra_banks = {}

    def hook_sites(self, ram):
        s = self.syms
        j = lambda t: b'\xC3' + t.to_bytes(2, 'little')
        want = [(MONTY, j(s['e_plot'])), (ENEMY, j(s['e_plot'])), (FLIP, j(s['e_flip']))]
        return [(a, bytes(ram[a - BANK_N:a - BANK_N + len(n)]), n) for a, n in want]

    def apply(self, snap):
        if snap.is128 and snap.port7ffd & 7 != C000_BANK:
            raise ValueError('Preliminary Monty entry must have bank 7 paged at C000')
        bad = T.check(snap)
        if bad:
            raise ValueError('not the Preliminary Monty dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        ram = bytearray(flat_of(snap))
        if self.hooks:
            self.sites = self.hook_sites(ram)
            for a, old, new in self.sites:
                ram[a - BANK_N:a - BANK_N + len(new)] = new
            for b, o in _bank_slots():
                snap.banks[b] = bytes(ram[o:o + BANK_N])
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]


class PlainPatch(Patch):
    name = 'Preliminary Monty plain conversion (alt ROM = Sinclair ROM 1)'

    def __init__(self):
        Patch.__init__(self, hooks=False)


# ---- machines for one hook event ---------------------------------------------------------------------------------------

def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def alt_of(patch):
    alt = bytearray(BANK_N)
    alt[:SLOT_N] = patch.altrom_low[1]
    alt[SLOT_N:BANK_N] = patch.page
    return alt


class Ns:
    """The Next side that lasts from event to event: sprite attributes, pattern RAM, NextReg 7, the state page."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(16384)         # not-address: size, mask or offset
        self.nr = {7: 0}
        self.state = bytearray(SLOT_N)
        self.state[:len(patch.hook_page_data)] = patch.hook_page_data
        self.pace = collections.Counter()

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs = [list(a) for a in self.attrs]
        q.pattern, q.nr, q.state = bytearray(self.pattern), dict(self.nr), bytearray(self.state)
        q.pace = collections.Counter()
        return q


class _Nm(hooklib.NextModel):
    """NextModel plus MMU 4: NextReg 0x54 = STATE maps the state page over slot 4, GAMEPG gives the game's page back."""

    def __init__(self, sim, ns, game4, **kw):
        self.ns, self.game4, self.mapped, self.badmap = ns, game4, False, 0
        hooklib.NextModel.__init__(self, sim, **kw)

    def nextreg(self, reg, v):
        m = self.sim.memory
        if reg == NR_MMU4:
            if v == STATE and not self.mapped:
                self.game4[:] = m[SLOT4:SLOT4 + SLOT_N]
                m[SLOT4:SLOT4 + SLOT_N] = self.ns.state
                self.mapped = True
            elif v == GAMEPG and self.mapped:
                self.ns.state[:] = m[SLOT4:SLOT4 + SLOT_N]
                m[SLOT4:SLOT4 + SLOT_N] = self.game4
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


def _run(sim, stop, limit=400000):   # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


SITE_BYTES = set()


def hook_event(patch, kind, mem, R, ns, alt, Sim, speed=0):
    """Run the original and the patched game from one hook site to where they meet (the plotter's entry, or the
    instruction after the flip's OUT). -> (failures, original memory after, patched memory after, NextModel)."""
    from .simpool import machine
    f = []
    sp0 = R[12]
    target = PLOT if kind == 'p' else FLIP_BACK

    def stop(r):
        return r[24] == target and r[12] == sp0
    so = machine(Sim, bytearray(mem), list(R), 'o', copy=True)
    if not _run(so, stop, 10):
        return ['original did not reach the meeting point'], None, None, None
    oa = bytes(so.memory)
    t_orig = so.registers[25] - R[25]
    pb = patched_mem(patch, mem, alt)
    sp = machine(Sim, pb, list(R), 'p', copy=True)
    ns.nr[7] = speed
    nm = _Nm(sp, ns, bytearray(SLOT_N), speed=speed, t_line=228, lines=311)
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
            if n > 400000:                                     # not-address: instruction budget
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
        f.append(('state page left mapped or a stray MMU 4 write', nm.mapped, nm.badmap))
    if sp0 - low[0] > MAX_CLEARANCE:
        f.append(('hook stack too deep', sp0 - low[0]))
    if ns.nr[7] != speed:
        f.append(('speed not restored', ns.nr[7], speed))
    bad_up = [k for k, v in nm.c.items() if k.endswith('!') and v]
    if bad_up:
        f.append(('pattern upload into a shown half', bad_up))
    pa = bytes(sp.memory)
    md = [a for a in range(hwaddr.SCREEN, 0x10000) if oa[a] != pa[a] and not 0 < (sp0 - a) & 0xFFFF <= MAX_CLEARANCE
          and a not in SITE_BYTES]
    if md:
        f.append(('memory differs', len(md), ['%04X' % a for a in md[:4]]))
    if ns.state[V_BAD]:
        f.append(('sprites dropped', ns.state[V_BAD]))
    return f, oa, pa, nm


# ---- the expected picture -------------------------------------------------------------------------------------------------

def _colour(a):
    """-> (sprite ink = palette offset, paper shown): ink + 8 * bright (ink = paper: the opposite ink); the paper is drawn
    (black, opaque) only on black-paper cells, else left to the ULA."""
    br = 8 if a & 0x40 else 0
    ink, pap = a & 7, a >> 3 & 7
    if ink == pap:
        ink = pap ^ 7
    return ink | br, pap == 0


def plot_record(mem, R):
    """The figure at a plot site: (row table index, column, lines, graphic bytes, ink, paper) or None off the table."""
    de, hl, col, lines = R[4] << 8 | R[5], R[6] << 8 | R[7], R[3], R[2]
    idx = ((hl - ROWS) & 0xFFFF) >> 1
    if idx > 255:
        return None
    g = bytes(mem[(de + k) & 0xFFFF] for k in range(6 * lines))
    y = min(max(idx + lines // 2 - 32, 0), 191)
    attr = mem[hwaddr.ATTR + (y >> 3) * 32 + ((col + 1) & 31)]
    return (idx, col, lines, g) + _colour(attr)


def figure_pixels(recs):
    """{(x, y): colour} of the opaque sprite pixels the records ask for, later figures over earlier ones."""
    px = {}
    for r in recs:
        if r is None:
            continue
        idx, col, lines, g, ink, pap = r
        for ln in range(lines):
            i = idx + ln
            if not 32 <= i < 224:
                continue
            for b in range(3):
                m, gr = g[6 * ln + 2 * b], g[6 * ln + 2 * b + 1]
                for k in range(8):
                    bit = 0x80 >> k
                    c = ('ink', ink) if gr & bit else 'black' if pap and not m & bit else None
                    if c is not None:
                        px[(32 + 8 * col + 8 * b + k, i)] = c
    return px


def sprite_pixels(ns):
    """{(x, y): colour} of every visible sprite's opaque pixels (higher sprite numbers on top)."""
    px = {}
    for a in ns.attrs:
        if not a[3] & 0x80:
            continue
        x0 = a[0] | (a[2] & 1) << 8
        y0 = a[1] | ((a[4] & 1) << 8 if a[3] & 0x40 else 0)
        four = a[3] & 0x40 and a[4] & 0x80
        base = (a[3] & 0x3F) * 256 + (128 if four and a[4] & 0x40 else 0)
        for yy in range(16):
            for xx in range(16):
                if four:
                    b = ns.pattern[base + yy * 8 + xx // 2]
                    v = b >> 4 if xx % 2 == 0 else b & 15
                    c = None if not v else ('ink', a[2] >> 4) if v & 1 else 'black'
                else:
                    c = ('8-bit', ns.pattern[base + yy * 16 + xx])
                if c is not None:
                    px[(x0 + xx, y0 + yy)] = c
    return px


# ---- the differential replay -------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original (C simulator); at every hook site run original and patched from the same state and compare
    registers (R included), memory and, at each flip, the shown sprite pixels against the figures plotted since the last
    flip. -> (Counter, examples[, states]); failures end in '!'."""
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
    fr = collections.Counter()
    pace = collections.defaultdict(list)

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
        if kind == 'p':
            recs.append(plot_record(mem, R))
            c['plots'] += 1
            c['plots monty' if pc == MONTY else 'plots enemy'] += 1
        t_b = ns.pace[kind] - ns.pace[kind + 'o']
        fl, oa, pa, nm = hook_event(patch, kind, mem, R, ns, alt, Sim)
        fr['T'] += ns.pace[kind] - ns.pace[kind + 'o'] - t_b
        fr[kind] += 1
        if oa is not None:
            A = hwaddr.ATTR
            c['visible colour cells the original wrote'] += sum(1 for k in range(hwaddr.ATTR_SIZE) if oa[A + k] != mem[A + k])
            c['visible colour cells a converted hook wrote'] += sum(1 for k in range(hwaddr.ATTR_SIZE) if pa[A + k] != oa[A + k])
        if kind == 'f':
            c['flips'] += 1
            if not fl:
                want, got = figure_pixels(recs), sprite_pixels(ns)
                c['sprite pixels compared'] += len(set(want) | set(got))
                c['most sprites'] = max(c['most sprites'], sum(1 for a in ns.attrs if a[3] & 0x80))
                if want != got:
                    wk, gk = set(want), set(got)
                    fl.append(('sprite pixels differ from the figures', len(wk - gk), len(gk - wk),
                               sum(1 for k in wk & gk if want[k] != got[k])))
                vis_cells.update(set(((y - 32) >> 3) * 32 + ((x - 32) >> 3) for x, y in want if 32 <= x < 288))
            del recs[:]
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    def frame_end(sim):
        st['frame'] += 1
        for k in ('T', 'p', 'f'):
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
    if not c['plots'] or not c['flips']:
        c['no coverage (plots %d, flips %d)!' % (c['plots'], c['flips'])] += 1
    for k in 'pf':
        if ns.pace[k + '#']:
            c['hook T/call %s' % k] = int(ns.pace[k] / ns.pace[k + '#'])
            c['extra T/call %s' % k] = int((ns.pace[k] - ns.pace[k + 'o']) / ns.pace[k + '#'])
            c['calls a frame worst %s' % k] = max(pace[k])
    if pace['T']:
        n = len(pace['T'])
        c['extra T a frame mean'] = int(sum(pace['T']) / n)
        c['extra T a frame worst'] = max(pace['T'])
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit cases and broken builds ------------------------------------------------------------------------------------------

def unit_tests(patch, states, neg=None):
    """Every collected state again at the four speeds (speed given back, registers, memory; pixels at flips)."""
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
            if kind == 'f' and not fl and figure_pixels(recs) != sprite_pixels(ns):
                fl.append('sprite pixels differ from the figures')
            for k in fl:
                c['%s at speed %d: %s!' % (kind, speed, k[0] if isinstance(k, tuple) else k)] += 1
    return c


def _rom_with(patch, old, new):
    code = bytearray(patch.rom_code)
    i = code.find(old)
    if i < 0:
        raise ValueError('negative control: bytes %s not in the hooks' % old.hex())
    while i >= 0:
        code[i:i + len(old)] = new
        i = code.find(old, i + 1)
    return bytes(code)


NEGATIVES = ('sprites never shown', 'R not handed back', 'speed left at 28 MHz', 'paper pixels left out')


def negative_patches(patch):
    out = []
    for n in NEGATIVES:
        if n == 'sprites never shown':          # attribute 3: OR 0xC0 -> OR 0x40 (5-byte form, not visible)
            p = Patch(rom_code=_rom_with(patch, b'\xF6\xC0', b'\xF6\x40'))
        elif n == 'R not handed back':          # LD A,DELTA_P -> LD A,DELTA_P + 1
            p = Patch(rom_code=_rom_with(patch, bytes((0x3E, DELTA_P, 0xCD)), bytes((0x3E, DELTA_P + 1, 0xCD))))
        elif n == 'speed left at 28 MHz':       # HLIB_SPEED_OUT_SP's POP AF / NEXTREG 7,A -> POP AF / 3 x NOP
            p = Patch(rom_code=_rom_with(patch, b'\xF1\xED\x92\x07', b'\xF1\x00\x00\x00'))
        else:                                   # LD A,EXPM_HI / JR Z -> LD A,EXPZ_HI: black paper holes see-through
            p = Patch(rom_code=_rom_with(patch, b'\x3E\x88\x28\x02', b'\x3E\x8C\x28\x02'))
        out.append((n, p))
    return out


def _applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(z80))
    return p


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and tail, with and without NEXLOAD: every register and every RAM byte 0x4000-0xFFFF is the
    snapshot's own (patched sites included) except the start-up tail's bytes in the printer buffer at start.tail."""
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
        ram = flat_of(s)
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN] and not TAIL <= a < TAIL + patch.max_tail]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


VIS_METHOD = ('attribute bytes each plot and flip event writes, original and hook build, at every event of the replay; '
              'cells checked = the screen cells each committed figure\'s sprite pixels lie in')
VIS_ZERO = ('the plotter 0xA4F3 ANDs and ORs pixels into the back screen only and no figure routine writes an attribute: a '
            'figure takes the ink of the room cell it is in, so no cell ever holds a figure colour')


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (plotter figures -> solid sprites committed at the flip; platforms, items, HUD stay on the ULA)' % ENGINE)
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
        ok = ok and not fails
        say('Verify    : %s  %d frames; plots %d (Monty %d, enemies %d), flips %d; %d sprite pixels compared; most sprites %d -> %s' % (
            os.path.basename(r), cc['frames'], cc['plots'], cc['plots monty'], cc['plots enemy'], cc['flips'],
            cc['sprite pixels compared'], cc['most sprites'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            hook T per call: %s; extra over the original: %s; worst calls a frame: %s' % (
            {k[-1]: v for k, v in cc.items() if k.startswith('hook T/call')},
            {k[-1]: v for k, v in cc.items() if k.startswith('extra T/call')},
            {k[-1]: v for k, v in cc.items() if k.startswith('calls a frame worst')}))
        say('            extra T a frame: mean %d, worst %d (of %d T a 128K frame)' % (
            cc['extra T a frame mean'], cc['extra T a frame worst'], 70908))
        vis = (cc['visible colour cells checked'], cc['visible colour cells a converted hook wrote'],
               cc['visible colour cells the original wrote'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, vis[0], vis[1], vis[2], '' if vis[2] else VIS_ZERO)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d' % (VIS_METHOD, vis[0], vis[1], vis[2]))
        u = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf and u['cases'] > 0
        say('Unit      : %d cases (collected states x 4 speeds) -> %s' % (u['cases'], 'PASS' if not uf else 'FAIL %s' % uf))
        for n, p in negative_patches(patch):
            _applied(p, z80)
            nc, _ = verify(p, r, stop=min(quick or 2000, 2000))
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            if n == 'speed left at 28 MHz':
                k += sum(v for kk, v in unit_tests(p, states).items() if kk.endswith('!'))
            got = bool(k) if nc['flips'] or nc['plots'] else None
            outcomes[n] = True if outcomes.get(n) or got else got if outcomes.get(n) is None else outcomes[n]
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED' if outcomes[n] is not None else 'never reached'))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
