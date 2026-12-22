"""Ms. Pac-Man (Atarisoft, 1984, 128K) engine 'ms_pac_man': the six figure records (Ms. Pac-Man, the ghosts, the fruit) as
hardware sprites over the game's own screen. Facts and design: games/ms_pac_man.md; hooks: asm/ms_pac_man_hooks.asm;
sites: docs/sites/ms_pac_man.json (cards patch.display-atomic-switch, patch.preserve-r).

Play runs in an IM 2 handler with DI: a draw loop ORs every active record onto the screen through one plotter (which
reads the screen and the maze copy back, so the ULA stays the original's), then a move loop takes random numbers from R.
One hook at the draw loop's tail commits all 6 records as sprites after the last figure (column-major graphic of 2 or 3
columns, 8 rows, at the record's screen address; colour = the record's attribute ink + 8 * bright); two hide hooks
(maze build, the handler's other mode) turn every figure sprite off. The game never writes 0x7FFD and never runs ROM
code: the hooks sit in alt ROM image 1, the commit maps its state page at slot 0. The engine brings its own verify and
boot check (the generic ones are 48K only).
"""
import collections
import hashlib
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, visiblecheck

ENGINE = 'ms_pac_man'
T = sitetable.load(ENGINE)
S = T.site
CMP = list(hooklib.CMP_R)               # R included: the move loop takes random numbers from R (LD A,R at 5 places)

DRAW, HEAD, MOVE = S('local.draw.tail'), S('local.draw.head'), S('local.move.head')
MAZE, MAZE_BODY = S('local.maze.build'), S('local.maze.body')
ALT, ALT_BODY = S('local.alt.frame'), S('local.alt.body')
FIRST, TABLE = S('local.figure.first'), S('figure.table')
FREEZES = {S('local.freeze.%s' % n): (n, S('local.freeze.%s.body' % n), k) for n, k in
           (('ghost', 'g'), ('death', 'd'), ('fruit', 'f'), ('flash', 'x'))}
# The delay hooks: sprites off, then the displaced CALL done by hand; they stop at the callee's entry, one return
# address deeper (END_SP).
DELAY, FLASH_WAIT = S('local.delay.body'), S('local.delay.flash.wait')
DELAYS = {S('local.delay.%s' % n): (n, b, k) for n, b, k in
          (('text_a', DELAY, 'h'), ('text_b', DELAY, 'i'), ('maze4', DELAY, 'w'), ('pause', DELAY, 'p'),
           ('flash0', FLASH_WAIT, 'y'))}
FREEZES.update(DELAYS)
END_SP = {v[2]: 2 for v in DELAYS.values()}   # not-address: bytes of the return address the hook pushed
HIDES = {MAZE: 'maze', ALT: 'alt', **{a: v[0] for a, v in FREEZES.items()}}
HIDE_KIND = {MAZE: 'm', ALT: 'a', **{a: v[2] for a, v in FREEZES.items()}}
HIDE_ENDS = dict({'m': MAZE_BODY, 'a': ALT_BODY}, **{v[2]: v[1] for v in FREEZES.values()})
HK = ''.join(HIDE_ENDS)                 # the hide kinds
TAIL = S('start.tail')
ROM_ORG = 0x2800                        # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their 16K bank
STATE = 21                              # not-address: z80tonex.STUB_PAGE_HI, the commit's state page (asm STATE)
SHADOW = 14                             # not-address: bank 7's first 8K page, the shown screen (asm SHADOW)
DMA_T = 5.92 / 8                        # not-address: 3.5 MHz T a zxnDMA copied byte (5.92 clocks of 28 MHz, N-Go board)
SHOW7 = 0x40                            # not-address: NextReg 0x69 bit 6, the ULA shows bank 7
EXP, KEYS = 0x100, 0x40                 # not-address: state page offsets (asm EXP, KEYS)
HC_END = 0x1600                         # not-address: state page offset: the hole cache's end (asm HC + 128 * 32)
NREC, REC_STEP, NSPR = 6, 32, 12        # not-address: records, record size, sprites (two a record)
BANK_N = hwaddr.BANK_SIZE
MAX_CLEARANCE = 64                      # not-address: stack bytes below SP a hook may leave different
SITES_HOOK = {DRAW: 3, **{a: 3 for a in HIDES}}  # not-address: bytes of game code each hook's JP covers
INTERIORS = {a + k: a for a, n in SITES_HOOK.items() for k in range(1, n)}
PCS = set(SITES_HOOK) | set(INTERIORS)


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 64K view the sites table reads (the converter's snapshot carries no machine field)."""
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(hwaddr.SCREEN) + bytes(flat)
        self.banks = [None] * 8
        for i, b in enumerate((5, 2, 0)):
            self.banks[b] = bytes(flat[i * BANK_N:(i + 1) * BANK_N])


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


def is_ms_pac_man(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        snap = _View(flat_of(snap))
    return T.accepts(snap)


def exp_table():
    """byte -> 4 pattern bytes, two 4-bit pixels each: 1 where the bit is set, 0 (transparent) where not."""
    t = bytearray(1024)
    for v in range(256):
        for i in range(4):
            t[v * 4 + i] = (v >> (7 - 2 * i) & 1) << 4 | (v >> (6 - 2 * i) & 1)
    return bytes(t)


class Patch:
    name = 'Ms. Pac-Man: figure records -> hardware sprites (alt ROM hooks, ULA kept, R handed back)'

    def __init__(self, hooks=True, rom_code=None, hide=True):
        self.hooks = hooks
        self.prof = load_profile() if hooks else None
        self.rom_code = (rom_code or bytes.fromhex(self.prof['hooks']['rom'])) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in self.prof['hooks']['syms'].items()} if hooks else {}
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) if hooks else b''
        self.setup_call = self.syms['setup'] if hooks else None
        page = bytearray(HC_END)                # zeros past EXP: the outside map's pads and the hole cache (no key held)
        page[EXP:EXP + 1024] = exp_table()
        page[KEYS:KEYS + 64] = b'\xFF' * 64     # no key held: every first pattern is written
        self.hook_page_data = bytes(page) if hooks else b''
        self.uses_printer_buffer = False
        self.hide = hide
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
        self.altrom_low = (ALT_PAGE + 1, rom[:8192])
        self.sites = []
        self.extra_banks = {}

    def hook_sites(self, ram):
        s = self.syms
        j = lambda t: b'\xC3' + t.to_bytes(2, 'little')
        want = [(DRAW, j(s['e_draw']))]
        if self.hide:
            want += [(MAZE, j(s['e_maze'])), (ALT, j(s['e_alt']))]
            want += [(a, j(s['e_' + v[0]])) for a, v in sorted(FREEZES.items())]
        return [(a, bytes(ram[a - BANK_N:a - BANK_N + len(n)]), n) for a, n in want]

    def apply(self, snap):
        if snap.is128 and snap.port7ffd & 7:
            raise ValueError('Ms. Pac-Man entry must have bank 0 paged at C000')
        ram = bytearray(flat_of(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Ms. Pac-Man dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        if self.hooks:
            self.sites = self.hook_sites(ram)
            for a, old, new in self.sites:
                ram[a - BANK_N:a - BANK_N + len(new)] = new
            snap.banks[5] = bytes(ram[:BANK_N])
            snap.banks[2] = bytes(ram[BANK_N:2 * BANK_N])
            snap.banks[0] = bytes(ram[2 * BANK_N:])
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]


class PlainPatch(Patch):
    name = 'Ms. Pac-Man plain conversion (alt ROM = Sinclair ROM 1)'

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
        self.shadow = bytearray(8192)           # not-address: bank 7's first page, the shown screen
        self.pace = collections.Counter()

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs = [list(a) for a in self.attrs]
        q.pattern, q.nr, q.state = bytearray(self.pattern), dict(self.nr), bytearray(self.state)
        q.shadow = bytearray(self.shadow)
        q.pace = collections.Counter()
        return q


class _Nm(hooklib.NextModel):
    """NextModel plus MMU 0: NextReg 0x50 = STATE maps the state page over 0x0000-0x1FFF, SHADOW bank 7's first page
    (the shown screen), 0xFF gives the alt ROM back; zxnDMA time charged at DMA_T a byte."""

    PAGES = {STATE: 'state', SHADOW: 'shadow', 0xFF: None}

    def __init__(self, sim, ns, alt, **kw):
        self.ns, self.alt, self.mapped, self.badmap, self.cur = ns, alt, False, 0, None
        hooklib.NextModel.__init__(self, sim, **kw)
        self.dma.stall = self._stall

    def _stall(self, n):
        self.real += n * DMA_T
        self.ns.pace['dma bytes'] += n

    def nextreg(self, reg, v):
        m = self.sim.memory
        if reg == 0x50:
            if v not in self.PAGES or self.PAGES[v] == self.cur:
                self.badmap += 1
            else:
                if self.cur:
                    getattr(self.ns, self.cur)[:] = m[0:0x2000]
                new = self.PAGES[v]
                m[0:0x2000] = getattr(self.ns, new) if new else self.alt[:0x2000]
                self.cur, self.mapped = new, new is not None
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


def _ends(kind):
    return (HEAD, MOVE) if kind in 'lc' else (HIDE_ENDS[kind],)


def _run(sim, stop, limit=400000):   # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def hook_event(patch, kind, mem, R, ns, alt, Sim, speed=0):
    """Run the original and the patched game from one state to the hook's continue point. kind 'l' loop back, 'c' commit,
    'm' maze, 'a' alt mode. -> (failures, original memory after, patched memory after, NextModel)."""
    from .simpool import machine
    f = []
    sp0 = R[12]
    ends = _ends(kind)
    spe = (sp0 - END_SP.get(kind, 0)) & 0xFFFF   # not-address: size, mask or offset

    def stop(r):
        return r[24] in ends and r[12] == spe
    o = bytearray(mem)
    so = machine(Sim, o, list(R), 'o', copy=True)
    if not _run(so, stop):
        return ['original did not reach the continue point'], None, None, None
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
            if n > 400000:                                     # not-address: instruction budget
                return ['patched did not reach the continue point'], None, None, None
    except Exception as e:                                     # a model failure is a failure of the case
        return ['patched code raised %s' % str(e)[:80]], None, None, None
    ns.pace[kind] += nm.now() - t0
    ns.pace[kind + '#'] += 1
    ns.pace[kind + 'o'] += t_orig                # not a hook cost: the original's own T over the same span
    ro, rp = so.registers, sp.registers
    diff = [k for k in CMP + [24] if ro[k] != rp[k]]
    if diff:
        f.append(('registers differ', diff, [ro[k] for k in diff], [rp[k] for k in diff]))
    if nm.mapped or nm.badmap:
        f.append(('state page left mapped or a stray MMU 0 write', nm.mapped, nm.badmap))
    if sp0 - low[0] > MAX_CLEARANCE:
        f.append(('hook stack too deep', sp0 - low[0]))
    if ns.nr[7] != speed:
        f.append(('speed not restored', ns.nr[7], speed))
    pa = bytes(sp.memory)
    md = [a for a in _diffs(oa, pa, hwaddr.SCREEN) if not 0 < (sp0 - a) & 0xFFFF <= MAX_CLEARANCE and a not in SITE_BYTES]
    if md:
        f.append(('memory differs', len(md), ['%04X' % a for a in md[:4]]))
    return f, oa, pa, nm


SITE_BYTES = set()


def _diffs(x, y, lo, step=256):
    """Addresses lo..0xFFFF where x and y differ (compared a block at a time)."""
    out = []
    for b in range(lo, 0x10000, step):
        e = min(b + step, 0x10000)
        if x[b:e] != y[b:e]:
            out += [a for a in range(b, e) if x[a] != y[a]]
    return out


# ---- the figures as the plotter draws them -----------------------------------------------------------------------------

def line_of(addr):
    h, l = addr >> 8 & 0xFF, addr & 0xFF
    return (h & 7) | (l >> 2 & 0x38) | ((h & 0x18) << 3)


def records(mem):
    """The records the draw loop plotted, in draw order (0xB3A0 first): (index, graphic, screen address, columns, attr)."""
    out = []
    for i in range(NREC):
        ix = FIRST - REC_STEP * i
        if not mem[ix + 6] or mem[ix + 23] & 0x14 == 4:
            continue
        g = mem[ix + 7] | mem[ix + 8] << 8
        s = mem[ix + 18] | mem[ix + 19] << 8
        out.append((i, g, s, 3 if mem[ix + 24] else 2, mem[ix + 9]))
    return out


def figure_pixels(mem, recs, wrap=True):
    """(x, line) of every figure pixel: column-major graphic, 8 rows a column, at the screen address; past column 31 the
    plotter goes on at column 1 (the tunnel, 0xC1F2) when wrap, else into the border (what the sprite shows)."""
    out = set()
    for i, g, s, ncol, a in recs:
        y0, c0 = line_of(s), s & 31
        for k in range(ncol):
            c = c0 + k
            if c > 31:
                if not wrap:
                    continue
                c -= 31
            for r in range(8):
                v = mem[(g + 8 * k + r) & 0xFFFF]
                y = y0 + r
                if y >= 192:
                    continue
                for b in range(8):
                    if v & (0x80 >> b):
                        out.add((c * 8 + b, y))
    return out


def hole_pixels(mem, recs):
    """(x, line) of every enclosed paper pixel the sprites fill with opaque black (nibble 2): per record, the zero pixels of
    its 24 x 8 box (column 2 empty for a two-column figure) not 4-connected to the box's edge; past column 31 the sprite
    goes into the border, as the ink."""
    out = set()
    for i, g, s, ncol, a in recs:
        y0, c0 = line_of(s), s & 31
        ink = {(8 * k + b, r) for k in range(ncol) for r in range(8) for b in range(8)
               if mem[(g + 8 * k + r) & 0xFFFF] & (0x80 >> b)}
        todo = [(x, y) for x in range(24) for y in range(8) if (x in (0, 23) or y in (0, 7)) and (x, y) not in ink]
        seen = set(todo)
        while todo:
            x, y = todo.pop()
            for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= q[0] < 24 and 0 <= q[1] < 8 and q not in seen and q not in ink:
                    seen.add(q)
                    todo.append(q)
        for x, y in set((x, y) for x in range(24) for y in range(8)) - seen - ink:
            if c0 * 8 + x < 256 and y0 + y < 192:
                out.add((c0 * 8 + x, y0 + y))
    return out


def screen_has(mem, px):
    """The pixels of px set on the screen of mem."""
    got = set()
    for x, y in px:
        a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3
        if mem[a] & (0x80 >> (x & 7)):
            got.add((x, y))
    return got


def sprite_pixels(ns, only=None, nib=1):
    """(x, line) of the shown sprites' pixels of one pattern value: 1 the ink, 2 the filled holes."""
    out = set()
    for n, a in enumerate(ns.attrs[:NSPR] if only is None else [ns.attrs[only]]):
        if not a[3] & 0x80:
            continue
        X, Y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        base = (a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0)
        for j in range(16):
            for i in range(16):
                b = ns.pattern[(base + j * 8 + i // 2) & 0x3FFF]
                on = (b >> 4 if not i & 1 else b) & 15
                px, py = X - 32 + i, Y - 32 + j
                if on == nib and 0 <= px < 256 and 0 <= py < 192:
                    out.add((px, py))
    return out


def shown_sprites(ns):
    return sum(1 for a in ns.attrs[:NSPR] if a[3] & 0x80)


def colour_of(attr):
    return (attr & 7) | (8 if attr & 64 else 0)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original (C simulator); at every hook site run original and patched from the same state and compare
    registers (R included), memory and, at each commit, the sprite pixels against the figures just plotted.
    -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = alt_of(patch)
    Sim = _rw()
    ns = Ns(patch)
    SITE_BYTES.clear()
    for a, old, new in patch.sites:
        SITE_BYTES.update(range(a, a + len(new)))
    states = []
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
        kind = ('c' if R[2] == 1 else 'l') if pc == DRAW else HIDE_KIND[pc]
        if collect and c['collected ' + kind] < collect:
            c['collected ' + kind] += 1
            states.append((kind, R, bytes(mem), ns.copy()))
        shown_before = shown_sprites(ns)
        t_b = ns.pace[kind] - ns.pace[kind + 'o']
        fl, oa, pa, nm = hook_event(patch, kind, mem, R, ns, alt, Sim)
        fr['T'] += ns.pace[kind] - ns.pace[kind + 'o'] - t_b
        fr[kind] += 1
        if kind == 'l':
            c['loop-backs'] += 1
        if kind in HK:
            c['hides (%s)' % HIDES[pc]] += 1
            c['sprites on at a hide'] += shown_before
            if not fl and shown_sprites(ns):
                fl.append(('sprites left on over a maze build or the other mode', shown_sprites(ns)))
            if not fl and ns.nr.get(0x69, 0) & SHOW7:
                fl.append('bank 7 left shown over a maze build or the other mode')
        if kind == 'c':
            c['commits'] += 1
            if not fl:
                fl += commit_checks(mem, ns, c)
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    def frame_end(sim):
        st['frame'] += 1
        if ns.nr.get(0x69, 0) & SHOW7 and not fr['c']:
            c['frames bank 7 shown without a commit'] += 1
            m = sim.memory
            n = hwaddr.ATTR - hwaddr.SCREEN + 768                                  # not-address: pixels and attributes
            scr = bytes(m.memory[1][:n]) if hasattr(m, 'memory') else bytes(m[hwaddr.SCREEN:hwaddr.SCREEN + n])
            at = n - 768                                                           # not-address: the attributes' offset
            cells = sum(1 for k in range(at, n) if scr[k] != ns.shadow[k])
            if scr[:at] != bytes(ns.shadow[:at]) or cells > 6 * NREC:            # more than a commit's cleaned cells
                c['frames the shown pixels lag the game screen'] += 1
                st['lag'] = st.get('lag', 0) + 1
                if st['lag'] == 10 and len(ex['shown-screen lag runs of 10+ frames start at frame']) < 8:
                    ex['shown-screen lag runs of 10+ frames start at frame'].append((st['frame'] - 9, '%04X' % sim.registers[24]))
                c['longest shown-screen lag (frames)'] = max(c['longest shown-screen lag (frames)'], st['lag'])
        if fr['c'] or not ns.nr.get(0x69, 0) & SHOW7:
            st['lag'] = 0
        for k in ('T', 'c', 'l', 'm', 'a'):
            pace[k].append(fr[k])
        fr.clear()
    fc, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    for a, b in INTERIORS.items():
        if hits[a] > hits[b] + 1:
            c['jump into a patched instruction (%X)!' % a] += 1
    c['frames'] = fc
    c['hooks never run'] = sum(1 for a in SITES_HOOK if not hits[a])
    for k in 'lc' + HK:
        if ns.pace[k + '#']:
            c['hook T/call %s' % k] = int(ns.pace[k] / ns.pace[k + '#'])
            c['extra T/call %s' % k] = int((ns.pace[k] - ns.pace[k + 'o']) / ns.pace[k + '#'])
    if pace['T']:
        n = len(pace['T'])
        c['extra T a frame mean'] = int(sum(pace['T']) / n)
        c['extra T a frame worst'] = max(pace['T'])
    c['DMA bytes a commit'] = int(ns.pace['dma bytes'] / max(1, ns.pace['c#']))
    c['hook T total'] = int(sum(v for k, v in ns.pace.items() if not k.endswith('#') and not k.endswith('o')))
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


def shown_attrs(mem):
    """The attributes the commit should show (asm shadow / cells): the game's, with each active record's 3 x 2 cells from
    its attribute address (past column 31 on at column 1) that hold its colour given the scenery's (the maze copy)."""
    out = bytearray(mem[hwaddr.ATTR:hwaddr.ATTR + 768])                    # not-address: attribute cells
    for i in range(NREC):
        ix = FIRST - REC_STEP * i
        if not mem[ix + 6] or mem[ix + 23] & 0x14 == 4:
            continue
        col = mem[ix + 9]
        for row in (0, 32):
            a = ((mem[ix + 20] | mem[ix + 21] << 8) + row) & 0xFFFF
            for n in range(3):
                if not hwaddr.ATTR <= a <= hwaddr.ATTR_END:
                    break
                k = a - hwaddr.ATTR
                if out[k] == col:
                    out[k] = mem[a + 0x2500]                               # not-address: the maze copy's offset
                a = a - 30 if a & 31 == 31 else a + 1
    return out


def commit_checks(mem, ns, c):
    """At a commit (mem: the state after the last figure was drawn): the sprites against the figures. -> failures."""
    fl = []
    recs = records(mem)
    want = figure_pixels(mem, recs)
    seen = want & screen_has(mem, want)
    c['figure pixels'] += len(want)
    if seen != want:          # a later figure's erase (CPL / AND of its old graphic, 0xBC44) cleared them on the ULA
        c['figure pixels a later figure erased on the ULA (the sprite keeps them)'] += len(want - seen)
    got = sprite_pixels(ns)
    c['sprite pixels compared'] += len(want | got)
    c['most sprites'] = max(c['most sprites'], shown_sprites(ns))
    tunnel = want - figure_pixels(mem, recs, wrap=False)
    if want - tunnel != got:
        fl.append(('sprite pixels differ from the figures', len(want - tunnel - got), len(got - want)))
    holes, got_h = hole_pixels(mem, recs), sprite_pixels(ns, nib=2)
    c['hole pixels filled (opaque black)'] += len(got_h)
    if holes != got_h:
        fl.append(('sprite hole fill differs from the figures\' enclosed paper', len(holes - got_h), len(got_h - holes)))
    if tunnel:
        c['tunnel pixels (plotter wraps to column 1, sprite does not)'] += len(tunnel)
    cells = collections.Counter()
    for i, g, s, ncol, a in recs:
        for n in (2 * i, 2 * i + 1):
            at = ns.attrs[n]
            if at[3] & 0x80 and at[2] >> 4 != colour_of(a):
                fl.append(('sprite colour differs from the record', n, at[2] >> 4, colour_of(a)))
        for x, y in figure_pixels(mem, [(i, g, s, ncol, a)]):
            cells[(y >> 3) * 32 + (x >> 3)] = a
    sh, at, bg = ns.shadow, hwaddr.ATTR - hwaddr.SCREEN, hwaddr.ATTR + 0x2500     # not-address: the maze copy's offset
    if not ns.nr.get(0x69, 0) & SHOW7:
        fl.append('the ULA does not show bank 7 after a commit')
    if sh[:at] != mem[hwaddr.SCREEN:hwaddr.ATTR]:
        fl.append(('shown pixels differ from the game screen', sum(1 for i in range(at) if sh[i] != mem[hwaddr.SCREEN + i])))
    clash = {k for k, a in cells.items() if mem[bg + k] != a}             # cells whose scenery has another colour
    c['visible colour cells checked'] += len(cells)
    fig = sum(1 for k in clash if sh[at + k] == cells[k])
    c['visible colour cells holding the figure colour'] += fig
    c['visible colour cells the original paints'] += sum(1 for k in clash if mem[hwaddr.ATTR + k] == cells[k])
    if fig:
        fl.append(('figure colour on the shown screen', fig))
    want = shown_attrs(mem)
    other = [k for k in range(768) if sh[at + k] != want[k]]                # not-address: attribute cells
    if other:
        fl.append(('shown attributes differ outside the figures\' cells', len(other), other[:4]))
    c['shown cells cleaned'] += sum(1 for k in range(768) if sh[at + k] != mem[hwaddr.ATTR + k])                # not-address: attribute cells
    return fl


# ---- unit cases and broken builds ------------------------------------------------------------------------------------------

def unit_tests(patch, states, neg=None):
    """Every collected state again at the four speeds (speed given back, registers, memory, sprites at commits)."""
    c = collections.Counter()
    alt = alt_of(patch)
    Sim = _rw()
    SITE_BYTES.clear()
    for a, old, new in patch.sites:
        SITE_BYTES.update(range(a, a + len(new)))
    for kind, R, mem, ns0 in states:
        if kind in HK:
            continue
        for speed in hooklib.CLOCKS:
            ns = ns0.copy()
            fl, oa, pa, nm = hook_event(patch, kind, bytearray(mem), R, ns, alt, Sim, speed=speed)
            c['cases'] += 1
            if kind == 'c' and not fl:
                fl = commit_checks(mem, ns, collections.Counter())
            for k in fl:
                c['%s at speed %d: %s!' % (kind, speed, k[0] if isinstance(k, tuple) else k)] += 1
    c.update(hide_unit(patch, states))
    return c


def hide_unit(patch, states):
    """hooklib.hide_cases: each collected hide state again with sprites 0-11 shown first, at the four speeds."""
    alt = alt_of(patch)
    Sim = _rw()

    def run(pc, st, speed):
        kind, R, mem, ns0 = st
        ns = ns0.copy()
        for i in range(NSPR):
            ns.attrs[i][3] |= 0x80
        fl, oa, pa, nm = hook_event(patch, kind, bytearray(mem), R, ns, alt, Sim, speed=speed)
        return [k[0] if isinstance(k, tuple) else k for k in fl], [i for i, a in enumerate(ns.attrs[:NSPR]) if a[3] & 0x80]
    c = collections.Counter()
    for pc, name in HIDES.items():
        c.update(hooklib.hide_cases([s for s in states if s[0] in HK and s[1][24] == pc], {pc: name}, run))
    c['hide cases'] = sum(v for k, v in c.items() if k.endswith(' ok') or k.endswith(' FAIL!'))
    return c


def _rom_with(patch, old, new):
    code = bytearray(patch.rom_code)
    i = code.find(old)
    while i >= 0:
        code[i:i + len(old)] = new
        i = code.find(old, i + 1)
    return bytes(code)


NEGATIVES = ('sprites never shown', 'R not handed back', 'sprites left on over a maze build', 'stale pattern cache',
             'figure cells not cleaned on the shown screen')


def _stale(patch):
    """The key test without the graphic's low byte (its JR NZ made NOP NOP): another frame of the same page is reused."""
    code = bytearray(patch.rom_code)
    i = code.find(b'\xDD\x7E\x07\xBE\x20')
    code[i + 4:i + 6] = b'\x00\x00'
    return bytes(code)


def negative_patches(patch):
    out = []
    for n in NEGATIVES:
        if n == 'sprites never shown':
            p = Patch(rom_code=_rom_with(patch, b'\xF6\xC0', b'\xF6\x40'))
        elif n == 'sprites left on over a maze build':
            p = Patch(hide=False)
        elif n == 'stale pattern cache':
            p = Patch(rom_code=_stale(patch))
        elif n == 'figure cells not cleaned on the shown screen':
            p = Patch(rom_code=_rom_with(patch, b'\x7E\xB9\x20\x01\x73', b'\x7E\xB9\x18\x01\x73'))   # cp c / jr nz -> jr
        else:
            p = Patch(rom_code=_rom_with(patch, b'\xD6\x07', b'\xD6\x06'))     # RADJ DELTA_C one short
        out.append((n, p))
    return out


def _applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(z80))
    return p


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and tail, with and without NEXLOAD: every register and every RAM byte 0x4000-0xFFFF is the
    snapshot's own (patched sites included) except the start-up tail's bytes in the printer buffer at start.tail."""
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


VIS_METHOD = ('at every commit of the replay: each screen cell a committed figure\'s pixels show in whose scenery (the maze '
              'copy, cell + 0x2500) has another colour; figure = such cells of the SHOWN screen (bank 7, which the commit '
              'copies from the game\'s bank 5 by zxnDMA and cleans) holding the record\'s colour; original = such cells of '
              'the game\'s screen (the plotter paints them, 0xBC62 / 0xC1DB; game memory keeps that store)')


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (figure records -> sprites over the kept ULA figures; maze, dots, text and HUD stay on the ULA)' % ENGINE)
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
    hide_cases = 0
    for r in list(a.rzx or []):
        cc, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails
        say('Verify    : %s  %d frames; commits %d; loop-backs %d; %d figure pixels; %d sprite pixels compared; most sprites %d; '
            'hook T total %d -> %s' % (os.path.basename(r), cc['frames'], cc['commits'], cc['loop-backs'],
                                        cc['figure pixels'], cc['sprite pixels compared'], cc['most sprites'], cc['hook T total'],
                                        'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            hook T per call: %s; extra over the original: %s; extra T a frame: mean %d, worst %d (of %d T a 128K frame)' % (
            {k[-1]: v for k, v in cc.items() if k.startswith('hook T/call')},
            {k[-1]: v for k, v in cc.items() if k.startswith('extra T/call')},
            cc['extra T a frame mean'], cc['extra T a frame worst'], 70908))
        say('            hides %s (sprites on at a hide %d); tunnel pixels %d' % (
            ', '.join('%d %s' % (cc['hides (%s)' % n], n) for n in HIDES.values()), cc['sprites on at a hide'],
            cc['tunnel pixels (plotter wraps to column 1, sprite does not)']))
        vis = (cc['visible colour cells checked'], cc['visible colour cells holding the figure colour'],
               cc['visible colour cells the original paints'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d' % ((VIS_METHOD,) + vis))
        say('Shown     : bank 7 by zxnDMA, %d bytes a commit; shown cells cleaned %d; frames bank 7 shown without a commit %d, '
            'its pixels behind the game screen in %d (longest run %d)' % (
                cc['DMA bytes a commit'], cc['shown cells cleaned'], cc['frames bank 7 shown without a commit'],
                cc['frames the shown pixels lag the game screen'], cc['longest shown-screen lag (frames)']))
        u = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf and u['cases'] > 0
        say('Unit      : %d cases (collected states x 4 speeds), %d hide cases (sprites 0-11 shown first) -> %s' % (
            u['cases'], u['hide cases'], 'PASS' if not uf else 'FAIL %s' % uf))
        hide_cases += u['hide cases']
        for n, p in negative_patches(patch):
            _applied(p, z80)
            nc, _ = verify(p, r, stop=min(quick or 2000, 2000))
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            if n == 'sprites left on over a maze build':
                k += sum(v for kk, v in hide_unit(p, states).items() if kk.endswith('!'))
            got = bool(k) if nc['commits'] else None
            outcomes[n] = True if outcomes.get(n) or got else got if outcomes.get(n) is None else outcomes[n]
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED' if outcomes[n] is not None else 'never reached'))
    if a.rzx:
        ok = ok and hide_cases > 0
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
