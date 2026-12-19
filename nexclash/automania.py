"""Automania (Mikro-Gen, 1985; a 48K game snapshotted on a 128K machine) engine 'automania': the moving figures as hardware
sprites over the game's own screen. Facts and design: games/automania.md; hooks: asm/automania_hooks.asm; sites: docs/sites/automania.json.

The game XORs every 16 x 16 figure onto the screen with ONE plotter (graphic number in A, position in two variables); a second
plot of the same graphic at the same place erases it. The plotter keeps writing the screen. Four hooks keep a table of the
figures that are drawn right now (graphic, x, y) and show each as one sprite: the plotter entry (a new key: take a table
entry, turn the graphic into a 4 bit pattern, show the sprite before the plot runs; a known key: an erase), the plotter tail
(an erase plot hides its sprite after the XOR) and the play-area clear and the room draw (every sprite hidden, the table emptied). Plots from
the four fixed-position scenery callers are left to the ULA.

The game never writes port 0x7FFD, never runs ROM code and plays no AY: nothing needs paging, so the engine brings its own
verify (the generic one refuses 128K). The verifier replays the recording on the ORIGINAL game (C simulator) and at every hook
site runs the displaced original code and the patched hook from the same state; it checks the sprite layer against the XOR rule.
"""
import collections
import hashlib
import os

from . import enginekit, hooklib, hwaddr, sitetable
from .detectors import is_automania  # noqa: F401  (the engine's detector lives with the others)

ENGINE = 'automania'
T = sitetable.load(ENGINE)
S = T.site
CMP = tuple(hooklib.CMP)

PLOT, EXIT, CLEAR, CELL = S('plotter.entry'), S('plotter.exit'), S('screen.clear'), S('local.cell.plotter')
ROOM = S('local.room.draw')
POS, GFX, ROWS = S('local.plot.pos'), S('gfx.table'), S('local.rows.table')
STATICS = tuple(S('local.plot.static%d' % i) + 3 for i in (1, 2, 3, 4))      # not-address: the CALLs are 3 bytes long
SCRATCH, TAIL = S('scratch.area'), S('start.tail')
SCRATCH_SIZE = 0x100                    # not-address: bytes of scratch.area the hooks use (state and the live-figure table)
LIVE_OFF, NLIVE = 0x20, 32              # not-address: the live-figure table's offset in scratch.area and its entries
ROW_PX = 16                             # not-address: rows and columns of a figure image
ROM_ORG = 0x2800                        # not-address: the hooks' origin in the alt ROM image
LUT4_ORG, TCOL_ORG = 0x3000, 0x3400     # not-address: the pattern lookup table and the colour table in the alt ROM image
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their 16K bank
BANK_N = hwaddr.BANK_SIZE
MAX_SPRITE_CLEARANCE = 64               # not-address: stack bytes below SP a hook may leave different
SITES_HOOK = {PLOT: 3, EXIT: 3, CLEAR: 3, ROOM: 3}      # not-address: bytes of game code each hook displaces
INTERIORS = {}
for _a, _n in SITES_HOOK.items():
    for _k in range(1, _n):
        INTERIORS[_a + _k] = _a
PCS = set(SITES_HOOK) | set(INTERIORS) | {CELL}

# One colour per figure type (RRRGGGBB), chosen by the finisher and listed in the pull request. A type is a group of graphics
# the game's own callers draw together (games/automania.md "Colours"): the figure types are told apart by the graphic range
# each caller family uses in the recording. The ink of every figure is the cell colour in the original; here it is a sprite colour.
COLOURS = {0: 0x1F,     # pickups and objects (graphics 0-66, 230-240; callers 0xB512 pair, 0xB693, 0xB762): cyan
           1: 0xFC,     # Wally, the player (163-168, callers 0xBCE4 / 0xBCEB): yellow, as his own paint 0x46 is
           2: 0xE0,     # walking and flying enemies (67-162, 244-255; callers 0xBC2E/0xBC39/0xBBF4/0xBBFF): red
           3: 0xE3,     # robots and room figures (170-229; callers 0xB6FE, 0xF3FC pair, 0xB74C, 0xB679, 0xF3B7 pair): magenta
           4: 0xFF,     # hazards (241-243; callers 0xB61E pair, 0xB5C6 pair, 0xF6A1): white
           5: 0x1C}     # the one graphic 169 (callers 0xD225, 0xD241): green
TYPE_OF = {}            # graphic number -> type
for _g in range(256):   # not-address: every graphic number
    TYPE_OF[_g] = (1 if 163 <= _g <= 168 else 5 if _g == 169 else 3 if 170 <= _g <= 229 else 4 if 241 <= _g <= 243
                   else 2 if 67 <= _g <= 162 or _g >= 244 else 0)


def load_profile():
    return enginekit.load_profile(ENGINE)


# ---- images, tables ----------------------------------------------------------------------------------------------------

def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


def image_words(get, g):
    """The 16 rows of graphic g as 16 bit integers (bit 15 = leftmost pixel)."""
    base = GFX + 32 * g                 # not-address: bytes of one graphic
    return [get(base + 2 * r) << 8 | get(base + 2 * r + 1) for r in range(ROW_PX)]


def lut4():
    out = bytearray()
    for b in range(256):                # not-address: every byte value
        for p in range(0, 8, 2):
            out.append((b >> (7 - p) & 1) << 4 | (b >> (6 - p) & 1))
    return bytes(out)


def tcol():
    return bytes(COLOURS_PAL.get(TYPE_OF.get(g, 0), 0) << 4 for g in range(256))    # not-address: one byte per graphic


COLOURS_PAL = {t: t for t in COLOURS}               # type -> palette offset (0-15); the hooks' setup writes COLOURS in this order


# ---- the patch --------------------------------------------------------------------------------------------------------

class Patch:
    name = 'Automania: figures -> hardware sprites (alt ROM hooks, state in scratch RAM)'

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
        if self.regblock + 120 > LUT4_ORG:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (0x2000, 0x4000)          # not-address: size, mask or offset
        from skoolkit import ROM128
        rom = open(ROM128[1], 'rb').read()
        page = bytearray(rom[0x2000:0x4000])    # not-address: size, mask or offset
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        page[LUT4_ORG - 0x2000:LUT4_ORG - 0x2000 + 1024] = lut4()           # not-address: 256 x 4 bytes
        page[TCOL_ORG - 0x2000:TCOL_ORG - 0x2000 + 256] = tcol()            # not-address: 256 bytes
        self.page = bytes(page)
        self.altrom_low = (ALT_PAGE + 1, rom[:8192])
        self.sites = []
        self.extra_banks = {}

    def hook_sites(self, ram):
        s = self.syms
        j = lambda t: b'\xC3' + t.to_bytes(2, 'little')
        want = [(PLOT, j(s['e_plot'])), (EXIT, j(s['e_exit'])), (CLEAR, j(s['e_clear'])), (ROOM, j(s['e_room']))]
        return [(a, bytes(ram[a - BANK_N:a - BANK_N + len(n)]), n) for a, n in want]

    def apply(self, snap):
        if snap.is128 and snap.port7ffd & 7:
            raise ValueError('Automania entry must have bank 0 paged at C000')
        ram = bytearray(flat_of(snap))
        if self.hooks:
            if any(ram[SCRATCH - BANK_N:SCRATCH - BANK_N + SCRATCH_SIZE]) or any(ram[TAIL - BANK_N:TAIL - BANK_N + self.max_tail]):
                raise ValueError('scratch.area or start.tail is not zero in this snapshot')
            self.sites = self.hook_sites(ram)
            for a, old, new in self.sites:
                if old != T.expected(self._name(a))[:len(new)]:
                    raise ValueError('unexpected code at %04X (%s)' % (a, old.hex()))
            for a, old, new in self.sites:
                ram[a - BANK_N:a - BANK_N + len(new)] = new
            snap.banks[5] = bytes(ram[:BANK_N])
            snap.banks[2] = bytes(ram[BANK_N:2 * BANK_N])
            snap.banks[0] = bytes(ram[2 * BANK_N:])
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]

    @staticmethod
    def _name(a):
        return {PLOT: 'plotter.entry', EXIT: 'plotter.exit', CLEAR: 'screen.clear', ROOM: 'local.room.draw'}[a]


class PlainPatch(Patch):
    name = 'Automania plain conversion (alt ROM = Sinclair ROM 1)'

    def __init__(self):
        Patch.__init__(self, hooks=False)


# ---- memory views and machines for one hook event -----------------------------------------------------------------------

class Ns:
    """The Next side that lasts from event to event: sprite attributes, pattern RAM, NextReg 7, the hooks' RAM."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(16384)         # not-address: size, mask or offset
        self.nr = {7: 0}
        self.scratch = bytearray(SCRATCH_SIZE)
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


def _run(sim, stop, limit=60000): # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


# ---- the sprite layer and the XOR rule ----------------------------------------------------------------------------------

def sprite_pixels(ns, i):
    """-> (pixels, palette offset) of sprite i inside the 256 x 192 area, or None when it is not shown; a string = a malformed one."""
    a = ns.attrs[i]
    if not a[3] & 0x80:
        return None
    if not (a[3] & 0x40 and a[4] & 0x80):
        return 'not a 4 bit sprite with attribute 4'
    base = (a[3] & 0x3F) * 256 + (128 if a[4] & 0x40 else 0)
    key = (tuple(a), bytes(ns.pattern[base:base + 128]))
    hit = _SPR_CACHE.get(key)
    if hit is not None:
        return hit
    hit = _sprite_pixels(a, ns.pattern, base)
    if len(_SPR_CACHE) > 20000:                   # not-address: cache size
        _SPR_CACHE.clear()
    _SPR_CACHE[key] = hit
    return hit


_SPR_CACHE = {}


def _sprite_pixels(a, pattern, base):
    x, y = a[0] + (a[2] & 1) * 256 - 32, a[1] + (a[4] & 1) * 256 - 32
    pix = set()
    for j in range(16):
        for k in range(16):
            b = pattern[base + j * 8 + k // 2]
            n = b >> 4 if k % 2 == 0 else b & 15
            if n > 1:
                return 'pattern nibble above 1'
            if n and 0 <= x + k <= 255 and 0 <= y + j <= 191:
                pix.add((x + k, y + j))
    return frozenset(pix), a[2] >> 4


def image_pixels(words, x, y):
    """(pixels a sprite can show, ink pixels that fall outside the 256 x 192 area)."""
    ok, lost = set(), 0
    for r, w in enumerate(words):
        for k in range(16):
            if w >> (15 - k) & 1:
                if 0 <= x + k <= 255 and 0 <= y + r <= 191:
                    ok.add((x + k, y + r))
                else:
                    lost += 1
    return frozenset(ok), lost


def xor_bytes(get, g, x, y):
    """{address: xor byte} the plotter writes for graphic g at (x, y): its own row table and arithmetic."""
    out = {}
    words = image_words(get, g)
    s, col = x & 7, x >> 3
    for r, w in enumerate(words):
        row = y + r
        base = get(ROWS + 2 * row) | get(ROWS + 2 * row + 1) << 8
        v = (w << 8) >> s
        for b in range(3):
            if b == 2 and s == 0:
                continue
            a = (base - 2 + col + b) & 0xFFFF
            out[a] = out.get(a, 0) ^ (v >> (16 - 8 * b) & 255)
    return out


# ---- one hook event -----------------------------------------------------------------------------------------------------

class Model:
    """What the sprites should be by the XOR rule, written apart from the hooks: key (graphic, x, y) -> (pixels, palette offset)."""

    def __init__(self):
        self.live = {}
        self.erasing = None
        self.cur = None

    def copy(self):
        q = Model()
        q.live, q.erasing, q.cur = dict(self.live), self.erasing, self.cur
        return q


def hook_event(patch, kind, get, R, ns, alt, Sim):
    """Run the displaced original and the patched hook from one state. kind: p plot entry, x plot tail, c play-area clear, r room draw.
    -> list of failures (strings / tuples). The register set after both must be equal; memory writes outside the hooks' RAM too."""
    f = []
    sp0 = R[12]
    end = {'p': PLOT + 3, 'x': EXIT + 3, 'c': CLEAR + 3, 'r': ROOM + 3}[kind]  # not-address: the displaced bytes

    def stop(r):
        return r[24] == end
    o = _O(get)
    so, _ = _machine(Sim, o, list(R), ns.copy(), 'o')
    if not _run(so, stop):
        return ['original did not return']
    p = _P(get, alt, ns)
    Rp = list(R)
    Rp[24] = {'p': patch.syms['e_plot'], 'x': patch.syms['e_exit'], 'c': patch.syms['e_clear'], 'r': patch.syms['e_room']}[kind]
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
            if n > 60000:                                  # not-address: size, mask or offset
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
    spf = ro[12]
    md = [a for a in set(o.ov) | set(p.ov) if not sp0 - MAX_SPRITE_CLEARANCE <= a < max(sp0, spf) and o[a] != p[a]]
    if md:
        f.append(('memory differs', len(md), sorted(md)[:4]))
    return f


def check_layer(ns, model, f, where):
    """The sprite layer against the model: the shown sprites (pixels and palette offset) as a multiset."""
    shown = collections.Counter()
    for i in range(128):
        if not ns.attrs[i][3] & 0x80:
            continue
        sp_ = sprite_pixels(ns, i)
        if isinstance(sp_, str):
            f.append((where + ': sprite %d: %s' % (i, sp_),))
        elif sp_ is not None:
            shown[sp_] += 1
            if i >= NLIVE:
                f.append((where + ': sprite %d shown outside the figure sprites' % i,))
    want = collections.Counter(model.live.values())
    if shown != want:
        f.append((where + ': shown sprites differ from the model', sum(shown.values()), sum(want.values())))


def plot_state(get, R):
    """At the plotter entry: what the game is about to plot, by its own data."""
    sp = R[12]
    ret = get(sp) | get(sp + 1) << 8
    g, x, y = R[0], get(POS), get(POS + 1) | get(POS + 2) << 8
    return {'g': g, 'x': x, 'y': y, 'ret': ret, 'static': ret in STATICS, 'key': (g, x, y)}


def entry_event(patch, get, R, ns, model, alt, Sim, c):
    f = hook_event(patch, 'p', get, R, ns, alt, Sim)
    st = plot_state(get, R)
    c['plots'] += 1
    model.erasing = None
    if ns.scratch[patch.syms['V_BAD'] - SCRATCH]:
        f.append(('entry hook found the table full',))
    st['before'] = {a: get(a) for a in xor_bytes(get, st['g'], st['x'], st['y'])}
    model.cur = st
    if st['static']:
        c['static plots'] += 1
    else:
        words = image_words(get, st['g'])
        px, lost = image_pixels(words, st['x'], st['y'])
        c['ink pixels past the edges'] += lost
        if st['key'] in model.live:
            model.erasing = st['key']
            c['erase plots'] += 1
        else:
            pal = COLOURS_PAL.get(TYPE_OF.get(st['g'], 0), 0)
            model.live[st['key']] = (px, pal)
            c['draw plots'] += 1
            c['sprite pixels compared'] += len(px)
            c['most sprites'] = max(c['most sprites'], len(model.live))
    check_layer(ns, model, f, 'plot entry')
    return f


def exit_event(patch, get, R, ns, model, alt, Sim, c):
    st = model.cur
    f = hook_event(patch, 'x', get, R, ns, alt, Sim)
    if st is None:
        return f + ['plot tail with no plot entry']
    exp = xor_bytes(get, st['g'], st['x'], st['y'])
    for a, before in st['before'].items():
        if a < hwaddr.ATTR:
            got = (get(a) ^ before) & 255
            if got != exp.get(a, 0):
                f.append(('the plot is not the image XOR', a, got, exp.get(a, 0)))
                break
        elif (get(a) ^ before) & 255:
            f.append(('figure plot changed an attribute byte', a))
    c['figure bytes compared'] += len(st['before'])
    if model.erasing is not None:
        model.live.pop(model.erasing, None)
        model.erasing = None
    model.cur = None
    check_layer(ns, model, f, 'plot tail')
    return f


def clear_event(patch, get, R, ns, model, alt, Sim, c, kind='c'):
    f = hook_event(patch, kind, get, R, ns, alt, Sim)
    c['play area clears' if kind == 'c' else 'room draws'] += 1
    c['sprites hidden by clears'] += len(model.live)
    c['figures with ink above the cleared area'] += sum(1 for k in model.live if k[2] < 24)   # not-address: first cleared line
    model.live.clear()
    model.erasing = None
    check_layer(ns, model, f, 'clear' if kind == 'c' else 'room draw')
    if any(ns.scratch[LIVE_OFF:LIVE_OFF + 4 * NLIVE]):
        f.append(('clear left entries in the live-figure table',))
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
        if pc == CELL:
            c['cell redraws'] += 1
            row, col = R[6], R[7]
            if any(k[1] < col * 8 + 8 and k[1] + 16 > col * 8 and k[2] < row * 8 + 8 and k[2] + 16 > row * 8 for k in model.live):
                c['cell redraws under a live figure'] += 1
            return
        kind = {PLOT: 'p', EXIT: 'x', CLEAR: 'c', ROOM: 'r'}[pc]
        if collect and c['collected ' + kind] < collect:
            c['collected ' + kind] += 1
            states.append((kind, list(R), bytes(M[a] for a in range(65536)), ns.copy(), model.copy()))
        if kind == 'p':
            fl = entry_event(patch, get, list(R), ns, model, alt, Sim, c)
        elif kind == 'x':
            fl = exit_event(patch, get, list(R), ns, model, alt, Sim, c)
        else:
            fl = clear_event(patch, get, list(R), ns, model, alt, Sim, c, kind)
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
    for k in 'pxcr':
        if ns.pace[k + '#']:
            c['hook T/call %s' % k] = int(ns.pace[k] / ns.pace[k + '#'])
    c['hook T total'] = int(sum(v for k, v in ns.pace.items() if not k.endswith('#')))
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit cases and broken builds ------------------------------------------------------------------------------------------

def unit_plot(patch, mem, g, x, y, ret, ns, model, alt, Sim, c):
    """One whole plot (entry hook, the game's own plotter, tail hook) on `mem`. -> failures."""
    R = [0] * 28
    sp = 0xFF00                                   # not-address: a free stack in the unit machine
    mem[sp], mem[sp + 1] = ret & 255, ret >> 8
    R[12], R[0], R[24] = sp, g, PLOT
    mem[POS], mem[POS + 1], mem[POS + 2] = x, y & 255, y >> 8
    fl = entry_event(patch, mem.__getitem__, list(R), ns, model, alt, Sim, c)
    if fl:
        return fl
    o = _O(mem.__getitem__)
    so, _ = _machine(Sim, o, list(R), Ns(patch), 'o')
    if not _run(so, lambda r: r[24] == EXIT, limit=80000): # not-address: instruction budget
        return ['original plot did not finish']
    for a, v in o.ov.items():
        mem[a] = v
    R2 = list(so.registers)
    return exit_event(patch, mem.__getitem__, R2, ns, model, alt, Sim, c)


UNIT_RET = 0xC123                                 # not-address: a return address that is none of the static callers'


def unit_tests(patch, flat, neg=None):
    """Every graphic at edge and middle positions through the real plotter; each followed by its erase plot; static callers, the
    full table, the clear. -> Counter."""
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
    pos = ((0, 24), (237, 100), (241, 40), (255, 175), (100, 0))
    for g in range(256):                          # not-address: every graphic number
        mem = bytearray(base)
        ns, model = Ns(patch), Model()
        for (x, y) in pos[:2] if g % 4 else pos:
            note(unit_plot(patch, mem, g, x, y, UNIT_RET, ns, model, alt, Sim, c), 'draw g %d x %d y %d' % (g, x, y))
        for (x, y) in pos[:2] if g % 4 else pos:
            note(unit_plot(patch, mem, g, x, y, UNIT_RET, ns, model, alt, Sim, c), 'erase g %d x %d y %d' % (g, x, y))
        if model.live:
            note(['sprites left after the erases'], 'g %d' % g)
    # a static caller draws no sprite; its erase neither
    mem = bytearray(base)
    ns, model = Ns(patch), Model()
    for ret in STATICS:
        for _ in range(2):
            note(unit_plot(patch, mem, 5, 120, 80, ret, ns, model, alt, Sim, c), 'static caller %04X' % ret)
    # keys that share a graphic, or a graphic and x: found by the whole key, erased in any order
    mem = bytearray(base)
    ns, model = Ns(patch), Model()
    keys = [(9, 10, 20), (9, 10, 21), (9, 11, 20), (8, 10, 20), (9, 10, 20 + 40), (9, 200, 20), (200, 10, 20), (9, 11, 21)]
    for k in keys + [keys[3], keys[0], keys[7], keys[1], keys[2], keys[5], keys[4], keys[6]]:
        note(unit_plot(patch, mem, k[0], k[1], k[2], UNIT_RET, ns, model, alt, Sim, c), 'shared key parts %r' % (k,))
    note([] if not model.live else ['sprites left after the erases'], 'shared key parts')
    # the table: NLIVE distinct figures fit, one more is not placed (counted), the clear empties it
    mem = bytearray(base)
    ns, model = Ns(patch), Model()
    for k in range(NLIVE):
        note(unit_plot(patch, mem, 1 + k, 8 * k % 240, 30 + k, UNIT_RET, ns, model, alt, Sim, c), 'fill %d' % k)
    c['table filled'] = len(model.live)
    R = [0] * 28
    R[12], R[24] = 0xFF00, CLEAR                  # not-address: a free stack in the unit machine
    m2, n2 = model.copy(), ns.copy()
    note(clear_event(patch, mem.__getitem__, R, n2, m2, alt, Sim, c), 'clear with a full table')
    R[24] = ROOM
    m2, n2 = model.copy(), ns.copy()
    note(clear_event(patch, mem.__getitem__, R, n2, m2, alt, Sim, c, 'r'), 'room draw with a full table')
    # a full table: the next draw is not placed and counted, the game is not touched
    f = unit_plot_full(patch, mem, ns, model, alt, Sim, c)
    note(f, 'draw into a full table')
    return c


def unit_plot_full(patch, mem, ns, model, alt, Sim, c):
    R = [0] * 28
    sp = 0xFF00                                   # not-address: a free stack in the unit machine
    mem[sp], mem[sp + 1] = UNIT_RET & 255, UNIT_RET >> 8
    R[12], R[0], R[24] = sp, 200, PLOT            # not-address: a graphic no filler used
    mem[POS], mem[POS + 1], mem[POS + 2] = 50, 90, 0
    f = hook_event(patch, 'p', mem.__getitem__, R, ns, alt, Sim)
    if ns.scratch[patch.syms['V_BAD'] - SCRATCH] != 1:
        f.append(('a full table was not counted',))
    ns.scratch[patch.syms['V_BAD'] - SCRATCH] = 0
    check_layer(ns, model, f, 'full table')
    c['full-table draws'] += 1
    return f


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
        i = code.index(pattern, a)
        for _ in range(skip):
            i = code.index(pattern, i + 1)
        return patched_rom(patch, ROM_ORG + i, new)
    st1 = b'\x21' + STATICS[1].to_bytes(2, 'little')
    out.append(('static caller not skipped', find('e_plot', st1, st1[:1] + bytes([st1[1] ^ 1]) + st1[2:])))
    out.append(('wrong x (31 for 32)', find('e_plot', b'\x11\x20\x00', b'\x11\x1F\x00')))
    out.append(('wrong y (31 for 32)', find('e_plot', b'\xC6\x20', b'\xC6\x1F')))
    out.append(('draw never shown', find('e_plot', b'\xF6\xC0', b'\xF6\x40')))
    out.append(('erase does not hide', find('e_exit', b'\xED\x91\x38\x00', b'\xED\x91\x38\x80')))
    out.append(('wrong colour table', find('e_plot', b'\x06' + bytes([TCOL_ORG >> 8]), b'\x06' + bytes([(TCOL_ORG >> 8) + 1]))))
    out.append(('clear does not empty the table', find('e_clear', b'\xED\xB0', b'\x00\x00')))
    out.append(('room draw does not wipe', patched_rom(patch, s['e_room'], b'\x00\x00\x00')))
    out.append(('clear does not hide', find('e_clear', b'\xED\x91\x38\x00', b'\xED\x91\x38\x80')))
    out.append(('wrong pattern byte order', find('e_plot', b'\x29\x29\x11' + LUT4_ORG.to_bytes(2, 'little'), b'\x29\x00\x11' + LUT4_ORG.to_bytes(2, 'little'))))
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
    say('Engine    : %s (XOR plots of figures -> sprites over the unchanged screen; scenery, panel and text stay on the ULA)' % ENGINE)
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
    tail = patch.stub_extra[-16:]
    want_pal = bytes(COLOURS.get(i, 0xFC) for i in range(16))      # offsets above the last type are never used
    if tail != want_pal:
        say('Palette   : the hooks\' setup palette %s is not COLOURS %s' % (tail.hex(), want_pal.hex()))
        ok = False
    flat = flat_of(zt.Z80Snapshot(z80))
    u = unit_tests(patch, flat)
    uf = {k: v for k, v in u.items() if k.endswith('!')}
    ok = ok and not uf
    say('Unit      : %d cases, %d full-table draws -> %s' % (u['cases'], u['full-table draws'], 'PASS' if not uf else 'FAIL %s' % uf))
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
        say('Verify    : %s  %d frames; plots %d (draw %d, erase %d, static %d), play-area clears %d, room draws %d; %d figure bytes and %d sprite pixels compared; '
            'most sprites %d; sprites still shown at the end %d; ink pixels past the edges %d; hook time %d T -> %s' % (
                os.path.basename(r), cc['frames'], cc['plots'], cc['draw plots'], cc['erase plots'], cc['static plots'], cc['play area clears'], cc['room draws'],
                cc['figure bytes compared'], cc['sprite pixels compared'], cc['most sprites'], cc['sprites shown at the end'],
                cc['ink pixels past the edges'], cc['hook T total'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            cell redraws %d, of them under a live figure %d; sprites hidden by clears %d (figures with ink above the cleared area %d)' % (
            cc['cell redraws'], cc['cell redraws under a live figure'], cc['sprites hidden by clears'], cc['figures with ink above the cleared area']))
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
