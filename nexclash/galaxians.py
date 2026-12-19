"""Galaxians clone (48K) - engine 'galaxians': every moving figure as a hardware sprite over the game's own XOR pixels
(overlay). Facts and decisions: games/galaxians.md; hooks: asm/galaxians_hooks.asm; sites: docs/sites/galaxians.json.

One XOR plotter draws and erases all 62 figures (the ship, its shot, bombs, explosions, the divers and the formation
aliens) from the 6-byte records at figure.table. The hooks keep a key per record (y, x, shape) and the plot of a record
whose key is the one stored is an erase; any other plot is a draw. Every pixel write stays the original's: the game
reads the screen for its hit test, so the sprites only cover the figures' ink. The ship is 20 rows tall: a second sprite
shows rows 16-19. Scenery, panel, score and text stay on the ULA; the hooks hide the sprites for the screen clear and
the Game over message.
"""
import collections
import copy
import hashlib
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, tailplace
from .detectors import is_galaxians      # noqa: F401  (the registry's detector)

T = sitetable.load('galaxians')
S = T.site
PLOT, CHECK, PTR = S('plotter.entry'), S('local.collision.plotter'), S('local.figure.pointer')
TABLE, RECSZ, NREC = S('figure.table'), S('figure.size'), S('figure.count')
CALL_A, CALL_B, CLEAR, MSG = S('local.figure.plot'), S('local.object.erase'), S('screen.clear'), S('local.message.game_over')
PRINT, HUD, LIVES, MAIN = S('local.text.printer'), S('local.hud.plot'), S('local.lives.plot'), S('main.loop')
PLOT_END, GFX = S('local.plotter.end'), S('gfx.table')
SCRATCH = S('scratch.area')
SCRATCH_SIZE = 0x800                    # not-address: the hooks' RAM (keys, nibble table, variables) in scratch.area
NIBOFF = 0x400                          # not-address: the nibble table's offset in scratch.area
KEYS = 4                                # not-address: bytes of a key (y, x, shape, shown)
VARS = 0x100                            # not-address: the variables' offset in scratch.area
V_INIT = SCRATCH + VARS + 0x0C
ROM_ORG = 0x386E
ALT_PAGE = 24
CMP = hooklib.CMP_R                     # every register, R included: the hooks keep R
SITE_NAMES = {CALL_A: ('local.figure.plot', 'e_a', PLOT, 'plot'),
              CALL_B: ('local.object.erase', 'e_b', CHECK, 'erase'),
              CLEAR: ('screen.clear', 'e_clr', CLEAR + 3, 'clear'),
              MSG: ('local.message.game_over', 'e_msg', PRINT, 'message')}
INTERIORS = {a + k: a for a in SITE_NAMES for k in (1, 2)}
COLOUR_NOTE = ('the colour of the record the game keeps for the figure (byte 3: ink, BRIGHT): the ship cyan, aliens red, '
               'magenta, cyan, yellow, white by their row, as the game paints them; the ship\'s red nose takes the ship\'s colour')
ROM_PAGE = hwaddr.BANK_SIZE // 2         # the alt ROM image is the 48K ROM's upper half: 0x2000-0x3FFF
ROM = hwaddr.BANK_SIZE                   # the 16K ROM ends here, RAM starts
PLOT_AT = (1, 400, 1500, 4000, 9000, 20000, 33000, 45000)    # not-address: plot counts at which a state is kept
DEAD = 96                               # stack bytes below SP a hook may leave different (its own pushes and calls)


def load_profile():
    return enginekit.load_profile('galaxians')


def _sym(prof, name):
    return int(prof['hooks']['syms'][name], 16)


class Patch:
    name = 'Galaxians figures -> hardware sprites over the XOR figures (altrom, keys in scratch RAM)'
    hook_page_data = b''
    uses_printer_buffer = True           # the game's stack and a working variable live in the printer buffer

    def __init__(self, prof=None, rom_code=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 + 100 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 120]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[ROM_PAGE:ROM])
        page[ROM_ORG - ROM_PAGE:ROM_ORG - ROM_PAGE + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, T.expected(n)[:3], bytes((0xCD,)) + self.syms[sym].to_bytes(2, 'little'))
                      for a, (n, sym, _r, _k) in SITE_NAMES.items()]
        self.extra_banks = {}

    def apply(self, snap):
        if not is_galaxians(snap):
            raise ValueError('Not the supported Galaxians snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - hwaddr.BANK_SIZE:a - hwaddr.BANK_SIZE + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        if any(ram[SCRATCH - hwaddr.BANK_SIZE:SCRATCH - hwaddr.BANK_SIZE + SCRATCH_SIZE]):
            raise ValueError('scratch.area is not empty in this snapshot')
        for a, old, new in self.sites:
            ram[a - hwaddr.BANK_SIZE:a - hwaddr.BANK_SIZE + len(new)] = new
        n = hwaddr.BANK_SIZE
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.tail_place = None
        tailplace.place(self, snap)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}


def build(source, destination):
    from . import z80tonex as zt
    p = Patch()
    zt.convert(str(source), str(destination), patch=p, quiet=True)
    return p


# ---------------------------------------------------------------------------------------------------------------
# The Next side: sprite attributes and patterns, the hooks' RAM
# ---------------------------------------------------------------------------------------------------------------

class NextState:
    def __init__(self):
        self.nr = {7: 0, 0x15: 1}
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.patp = 0
        self.ports = []
        self.sel = 0
        self.scratch = bytearray(SCRATCH_SIZE)        # the hooks' RAM: persists between hooks, the game never sees it

    def copy(self):
        q = NextState()
        q.nr, q.attr, q.pat = dict(self.nr), [list(a) for a in self.attr], bytearray(self.pat)
        q.patp, q.sel, q.scratch = self.patp, self.sel, bytearray(self.scratch)
        return q

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % hwaddr.BANK_SIZE] = val
            self.patp += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80) and bool(self.nr.get(0x15, 0) & 1)

    def shown(self):
        return [i for i in range(128) if self.visible(i)]

    def pixels(self, i, problems=None):
        """{(x, y): palette offset} of sprite i's ink in ULA coordinates, inside the screen."""
        out = {}
        a0, a1, a2, a3, a4 = self.attr[i]
        if not self.visible(i):
            return out
        if not (a3 & 0x40 and a4 & 0x80):
            if problems is not None:
                problems.append('sprite %d is not a 4-bit sprite' % i)
            return out
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            for k in range(8):
                b = self.pat[base + j * 8 + k]
                for n, v in ((0, b >> 4), (1, b & 15)):
                    if v:
                        if v != 1 and problems is not None:
                            problems.append('sprite %d pixel index %d' % (i, v))
                        if 0 <= y + j < 192 and 0 <= x + 2 * k + n < 256:
                            out[(x + 2 * k + n, y + j)] = a2 >> 4
        return out


def screen_xy(a):
    return ((a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38))


def layer_pixels(layer):
    out = set()
    for a, m in layer.items():
        x, y = screen_xy(a)
        for k in range(8):
            if m >> (7 - k) & 1:
                out.add((x + k, y))
    return out


def palette_of(col):
    """The palette offset a record's colour byte gives: ink + 8 x BRIGHT."""
    return (col & 7) | (8 if col & 0x40 else 0)


def image_at(get, rec_y, rec_x, hl, b, c):
    """The ink pixels of an image (c rows of b bytes at hl) drawn at the record's place: {(x, y)}."""
    out = set()
    for r in range(c):
        for k in range(b):
            v = get(hl + r * b + k)
            for n in range(8):
                if v & (0x80 >> n):
                    xx, yy = (rec_x & 0xF8) + k * 8 + n, rec_y + r
                    if 0 <= yy < 192 and 0 <= xx < 256:
                        out.add((xx, yy))
    return out


def shift_of(get, hl, b, c):
    """The window's start for an image b bytes wide (the hook's rule): 0 unless b is 3."""
    if b != 3:
        return 0
    o0 = o2 = 0
    for r in range(c):
        o0 |= get(hl + 3 * r)
        o2 |= get(hl + 3 * r + 2)
    if not o0:
        return 8
    if not o2:
        return 0
    lo = 0
    while not o0 << lo & 0x80:
        lo += 1
    return lo & 0xFE


def expected_sprite(get, rec, hl, b, c):
    """What a draw leaves: ([(sprite id, attributes, 128 pattern bytes)], hidden ids). The independent model."""
    y, x, col = get(rec), get(rec + 1), get(rec + 3)
    i = (rec - TABLE) // RECSZ
    s = shift_of(get, hl, b, c)
    rows = []
    for r in range(c):
        v = 0
        for k in range(b):
            v = v << 8 | get(hl + r * b + k)
        v <<= 8 * (3 - b)
        v = (v << s >> 8) & 0xFFFF
        pix = [(v >> (15 - n)) & 1 for n in range(16)]
        rows.append(bytes((0x10 if pix[2 * k] else 0) | (1 if pix[2 * k + 1] else 0) for k in range(8)))
    pal = palette_of(col)
    blank = bytes(8)
    a2 = (pal << 4) | ((x & 0xF8) + s + 32) >> 8
    out = [(i, [((x & 0xF8) + s + 32) & 255, (y + 32) & 255, a2, 0xC0 | i, 0x80], b''.join((rows[:16] + [blank] * 16)[:16]))]
    if c > 16:
        out.append((64 + i, [((x & 0xF8) + s + 32) & 255, (y + 48) & 255, a2, 0xC0 | i, 0xC0],
                    b''.join((rows[16:] + [blank] * 16)[:16])))
    return out


def pat_of(ns, attr):
    base = (attr[3] & 0x3F) * 256 + (128 if attr[4] & 0x40 else 0)
    return bytes(ns.pat[base:base + 128])


# ---------------------------------------------------------------------------------------------------------------
# One event: original and patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get = get
        self.ov = {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= ROM:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: alt ROM below the RAM, site bytes patched, the hooks' RAM from the Next state."""

    def __init__(self, get, alt, psite, ns):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.ns, self.romw = alt, psite, ns, 0

    def __getitem__(self, a):
        if a < ROM:
            return self.alt[a]
        if SCRATCH <= a < SCRATCH + SCRATCH_SIZE:
            return self.ns.scratch[a - SCRATCH]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < ROM:
            self.romw += 1
        elif SCRATCH <= a < SCRATCH + SCRATCH_SIZE:
            self.ns.scratch[a - SCRATCH] = v
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:    # NextReg read: NR 7 reads back the programmed speed in bits 1:0
            return self.ns.nr.get(self.ns.sel, 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _run(sim, stop, limit=400000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[ROM_PAGE:ROM] = patch.page
    return alt


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def event(patch, pc, get, R, ns, alt, psite):
    """The original from the site to the resume point, and the patched code to the same point, from the same state.
    -> (failures, hook T minus the original's)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop = SITE_NAMES[pc][2]
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    p = _OvP(get, alt, psite, ns)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    speed = ns.nr.get(7, 0)
    try:
        reached = _run(sp, stop)
    except Exception as x:                     # a broken hook running away (a negative control)
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, 0
    if not reached:
        fl.append('hook did not reach the resume point')
        return fl, 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr.get(7, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(7, 0)))
    if ports != ns.ports[n0:]:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[n0:][:3]))
    del ns.ports[n0:]
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        vo = o.ov.get(a, get(a))
        vp = p.ov.get(a, get(a))
        if top - DEAD <= a < top and (a in p.ov or a in o.ov):     # dead stack below the live SP
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    return fl, sp.registers[25] - so.registers[25]


# ---------------------------------------------------------------------------------------------------------------
# Verify: the recording, every figure plot, the truth from the plotter's own writes
# ---------------------------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, every=1, progress=None, collect=0):
    """Replay the RZX on the original (each segment from its own snapshot); an event at every site; each record's XOR
    pixels (the plotter's writes while that record is plotted) against its sprites at every main loop head.
    -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    SITE = set(SITE_NAMES)
    INTER = set(INTERIORS)
    cnt = collections.Counter()
    states = []

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.reset()

        def reset(h):
            h.ns = NextState()
            h.lay = collections.defaultdict(dict)
            h.pal = {}
            h.cur = None
            h.dirty = False

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            h.reset()
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress and n % 1000 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def get(h, a):
            m = h.mem
            return m.m[a] if hasattr(m, 'm') else m[a]

        def word(h, a):
            return h.get(a) | h.get(a + 1) << 8

        def on_write(h, a, v, pc, mem):
            if a in psite:
                h.fail('game wrote a patch site', (a,))
            if SCRATCH <= a < SCRATCH + SCRATCH_SIZE:
                h.fail('game wrote the hooks RAM', (a,))
            if not hwaddr.SCREEN <= a < hwaddr.ATTR:
                return
            old = h.get(a)
            if PLOT <= pc < PLOT_END and h.cur is not None:
                d = old ^ v
                if d:
                    L = h.lay[h.cur]
                    L[a] = L.get(a, 0) ^ d
                    if not L[a]:
                        del L[a]
                    h.dirty = True
            else:
                for i, L in h.lay.items():                 # another writer replaces the byte: the figure's pixels
                    if L.pop(a, None):                     # in it are gone from the screen
                        c['other writes over figure pixels'] += 1
                        h.dirty = True

        def before(h, pc):
            if pc in SITE:
                kind = SITE_NAMES[pc][3]
                c[kind] += 1
                cnt[pc] += 1
                if pc in (CALL_A, CALL_B):
                    rec = h.word(PTR)
                    slot = (rec - TABLE) // RECSZ
                    if not 0 <= slot < NREC or (rec - TABLE) % RECSZ:
                        h.fail('figure plot for a record outside the table', (rec,))
                        h.cur = None
                    else:
                        h.cur = slot
                        h.pal[slot] = palette_of(h.get(rec + 3))
                        h.dirty = True
                    if collect and len(states) < collect and c['plot'] + c['erase'] in PLOT_AT:
                        states.append((list(h.R), bytes(h.get(a) for a in range(65536)), h.ns.copy()))
                elif pc in (CLEAR, MSG):
                    h.lay.clear()                          # the screen's figures are gone or the sprites are off
                    h.dirty = True
                    if collect and len(states) < collect + 4 and not [s for s in states if s[0][24] == pc]:
                        R2 = list(h.R)
                        states.append((R2, bytes(h.get(a) for a in range(65536)), h.ns.copy()))
                fl, t = event(patch, pc, h.get, h.R, h.ns, alt, psite)
                c['hook T (28 MHz, patched minus original)'] += t
                for k in fl:
                    h.fail('%s: %s' % (kind, k))
            elif pc in INTER:
                cnt[pc] += 1
            elif pc in (HUD, LIVES):
                h.cur = None
            elif pc == MAIN and h.dirty:
                h.dirty = False
                c['loop heads'] += 1
                if c['loop heads'] % every == 0:
                    h.compare()

        def compare(h):
            c['figure checks'] += 1
            ns = h.ns
            prob = []
            seen = set()
            for i in range(NREC):
                truth = layer_pixels(h.lay.get(i, {}))
                got = ns.pixels(i, prob)
                got.update(ns.pixels(64 + i, prob))
                seen.update((i, 64 + i))
                if truth != set(got):
                    h.fail('figure %d != sprite' % i, (sorted(truth - set(got))[:3], sorted(set(got) - truth)[:3]))
                elif truth:
                    c['sprite pixels compared'] += len(truth)
                    c['figures on show'] += 1
                    if set(got.values()) != {h.pal.get(i)}:
                        h.fail('figure %d colour' % i, (sorted(set(got.values())), h.pal.get(i)))
            for i in range(128):
                if i not in seen and ns.visible(i):
                    h.fail('sprite %d shown' % i)
            for k in prob[:3]:
                h.fail('sprite format', (k,))
            c['most sprites on show'] = max(c['most sprites on show'], len(ns.shown()))

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    for a in INTER:
        if cnt[a]:
            c['jump into a patched instruction (%04X)!' % a] += 1
    c['plot'] = cnt[CALL_A]
    c['erase'] = cnt[CALL_B]
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------------------------
# Unit tests: every image, edge positions, every key state, the clear and message hooks with all sprites shown
# ---------------------------------------------------------------------------------------------------------------

def _prep_state(base_ns, shown):
    ns = base_ns.copy()
    ns.ports = []
    for k in range(128):
        ns.attr[k] = [40, 40, 0, 0xC0 | (k & 63), 0x80 | (k & 64)] if shown and (k & 63) < NREC else [0] * 5
    return ns


def unit_tests(patch, states, neg=True, per=1):
    """The plot hooks over every image of the game's table, at the edges, from each key state and each CPU speed; the
    clear and message hooks from every captured state with all sprites shown. Expected results come from
    expected_sprite (independent of the hook's code)."""
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    plot_states = [s for s in states if s[0][24] in (CALL_A, CALL_B)]
    for n, (R, mem, ns0) in enumerate(plot_states[:per]):
        get0 = mem.__getitem__
        w = lambda a: mem[a] | mem[a + 1] << 8
        for img in range(0, 160, 1 if neg else 3):
            hl = w(GFX + 2 * img)
            b, rows = mem[hl], mem[hl + 1]
            data = hl + 2
            for slot, (y, x) in ((img % NREC, ((img * 7) % 190 + 1, (img * 13) % 256)), ((img * 5 + 1) % NREC, (191 - rows, 248)),
                                 ((img * 3 + 2) % NREC, (0, 0))):
                for mode in ('new', 'again', 'other'):
                    m = bytearray(mem)
                    rec = TABLE + RECSZ * slot
                    col = (0x42, 0x43, 0x45, 0x46, 0x47, 0x05)[(img + slot) % 6]
                    m[rec:rec + 4] = bytes((y, x, (img * 8) & 0xFF, col))
                    m[PTR], m[PTR + 1] = rec & 255, rec >> 8
                    ns = _prep_state(ns0, shown=mode != 'new')
                    ns.nr[7] = (img + slot) % 4
                    for k in range(KEYS * NREC):
                        ns.scratch[k] = 0
                    if mode != 'new':
                        ns.scratch[KEYS * slot:KEYS * slot + 4] = bytes((y, x, (img * 8) & 0xFF, 1)) if mode == 'again' \
                            else bytes((y ^ 1, x, (img * 8) & 0xFF, 1))
                    R2 = list(R)
                    R2[24] = CALL_A if img % 2 == 0 else CALL_B
                    R2[6], R2[7], R2[2], R2[3] = data >> 8, data & 255, b, rows
                    R2[4], R2[5] = 0x40, 0x80
                    fl, _t = event(patch, R2[24], m.__getitem__, R2, ns, alt, psite)
                    bad = list(fl)
                    gm = m.__getitem__
                    if mode == 'again':
                        for i in (slot, 64 + slot):
                            if ns.visible(i):
                                bad.append('sprite %d left shown by the erase' % i)
                    else:
                        want = expected_sprite(gm, rec, data, b, rows)
                        for i, attr, pat in want:
                            if ns.attr[i] != attr or pat_of(ns, ns.attr[i]) != pat:
                                bad.append('sprite %d: %s, expected %s' % (i, ns.attr[i], attr))
                        if rows <= 16 and ns.visible(64 + slot):
                            bad.append('second sprite left shown')
                        truth = image_at(gm, y, x, data, b, rows) if shift_of(gm, data, b, rows) >= 0 else set()
                        got = set(ns.pixels(slot)) | set(ns.pixels(64 + slot))
                        if got != truth:
                            bad.append('pixels %s != image %s' % (sorted(got - truth)[:2], sorted(truth - got)[:2]))
                    k = 'plot hook %s%s' % (mode, ' (20 rows)' if rows > 16 else '')
                    c[k + (' FAIL!' if bad else ' ok')] += 1
                    if bad and c['  example'] < 4:
                        c['  example'] += 1
                        c['  %s img=%d slot=%d y=%d x=%d: %s' % (k, img, slot, y, x, str(bad[:2])[:160])] += 1
    for pc in (CLEAR, MSG):
        for n, (R, mem, ns0) in enumerate(states[:12]):
            for speed in range(4):
                ns = _prep_state(ns0, shown=True)
                ns.nr[7] = speed
                for k in range(KEYS * NREC):
                    ns.scratch[k] = 1 if k % KEYS == 3 else 0xA5
                R2 = list(R)
                R2[24] = pc
                fl, _t = event(patch, pc, mem.__getitem__, R2, ns, alt, psite)
                bad = list(fl) + ['sprite %d left shown' % k for k in ns.shown()]
                if any(ns.scratch[k] for k in range(KEYS * NREC)):
                    bad.append('keys not forgotten')
                k = '%s hook' % SITE_NAMES[pc][3]
                c[k + (' FAIL!' if bad else ' ok')] += 1
                if bad and c['  example'] < 4:
                    c['  example'] += 1
                    c['  %s: %s' % (k, str(bad[:2])[:160])] += 1
    return c


def _broken(patch, sym, new):
    q = copy.copy(patch)
    a = patch.syms[sym] - ROM_PAGE
    page = bytearray(patch.page)
    page[a:a + len(new)] = new
    q.page = bytes(page)
    return q


def negative_patches(patch):
    no_a = copy.copy(patch)
    no_a.sites = [s for s in patch.sites if s[0] != CALL_A]
    no_m = copy.copy(patch)
    no_m.sites = [s for s in patch.sites if s[0] != MSG]
    return [('plot hook leaves the CPU at 28 MHz', _broken(patch, 'neg_spd', b'\0\0\0')),
            ('sprites one row low', _broken(patch, 'neg_y', b'\xC6\x21')),
            ('ink lost in the pattern upload', _broken(patch, 'neg_ink', b'\0\0')),
            ('plot hook never shows the sprite', _broken(patch, 'neg_skip', b'\0\0\0')),
            ('key never stored (an erase is a draw)', _broken(patch, 'neg_key', b'\0\0')),
            ('erase leaves the sprite', _broken(patch, 'neg_hide', b'\0\0\0')),
            ('screen clear leaves the sprites', _broken(patch, 'neg_clr', b'\0\0\0')),
            ('message leaves the sprites', _broken(patch, 'neg_msg', b'\0\0\0')),
            ('plot hook loses a register (HL, DE swapped)', _broken(patch, 'neg_spd', b'\xED\x92\x07\xD1\xE1')),
            ('R off by one', _bump(patch, 'hp_out', 1)),
            ('plot site not applied', no_a),
            ('message site not applied', no_m)]


def _bump(patch, sym, off):
    q = copy.copy(patch)
    a = patch.syms[sym] - ROM_PAGE + off
    page = bytearray(patch.page)
    page[a] = (page[a] + 1) & 255
    q.page = bytes(page)
    return q


# ---------------------------------------------------------------------------------------------------------------
# The whole run
# ---------------------------------------------------------------------------------------------------------------

def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : galaxians (one XOR plotter, every figure a sprite over the ULA ink, keys per record)')
    plain = os.path.join(str(out), name + '.nex')
    conv = zt.convert(str(z80), plain, None, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, str(z80), None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(str(out), name + '_sprites.nex')
    conv = zt.convert(str(z80), spr, None, True, quiet=True, patch=patch)
    tail = patch.tail_place
    bad2 = check(spr, str(z80), patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    say(tailplace.line(tail))
    ok = not bad and not bad2
    say('Colours   : %s' % COLOUR_NOTE)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure checks'] or not c['sprite pixels compared']:
            fails['no figure sprite compared: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nm, q in negs:
            nc = verify(q, r, stop=min(quick or 1500, 1500))[0]
            if not any(k.endswith('!') for k in nc) and not any(k.endswith('FAIL!') for k in unit_tests(q, states, neg=False)):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negs})
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')),
            len(negs) - len(missed), len(negs)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d plots, %d erases, %d clears, %d figure checks, %d sprite pixels, '
            'most sprites %d, hook time %.1f T per site (28 MHz) -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['plot'], c['erase'], c['clear'], c['figure checks'],
                c['sprite pixels compared'], c['most sprites on show'],
                c['hook T (28 MHz, patched minus original)'] / max(1, c['plot'] + c['erase'] + c['clear'] + c['message']),
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
