"""Sir Lancelot (Melbourne House, 1984, 48K) - engine 'sir_lancelot': the moving figures as hardware sprites over the
game's own XOR pixels (overlay). Facts and decisions: games/sir_lancelot.md; hooks: asm/sir_lancelot_hooks.asm;
sites: docs/sites/sir_lancelot.json.

One mover (site local.mover.entry) draws every moving figure: Lancelot (record local.rec.player), the guards and
creatures (four records of 7 bytes from local.rec.guards) and the lives row (one call a life from the loop at
local.lives.call, the loop counter on the stack). It paints the figure's attribute cells, XORs the old and the new
16 x 16 image into the screen in one pass (plotter.entry) and commits the record. The hook after the pass
(local.mover.commit) shows the figure on a sprite over its pixels, in the colour the painter just used; the room
clear (screen.clear) hides every sprite. Every pixel and attribute write stays the game's: it reads figure pixels
(collisions) and painted cells (ladders, walls, figure against figure), so the painter is NOT skipped and no clash
is removed - the sprites sit exactly over the figures the game draws.
"""
import collections
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, tailplace
from .detectors import is_sir_lancelot      # noqa: F401  (the registry's detector)

T = sitetable.load('sir_lancelot')
S = T.site
ROM_ORG = 0x386E                # not-address: the alt ROM image's free span starts here (the register block's home)
ALT_PAGE = 24
MOVER, COMMIT, CLEAR = S('local.mover.entry'), S('local.mover.commit'), S('screen.clear')
PLOT, PLOT_ROW = S('plotter.entry'), S('local.plotter.row')
PLAYER, LIVES, GUARDS = S('local.rec.player'), S('local.rec.lives'), S('local.rec.guards')
COLOUR_AT, LIVES_AT = S('local.var.colour'), S('local.var.lives')
GUARD_STRIDE, GUARD_N, LIVES_ID, LIVES_MAX = 7, 4, 5, 10
NSPR = LIVES_ID + LIVES_MAX     # sprites 0 Lancelot, 1-4 guards, 5-14 the lives row
NEW_PHASE, OLD_PHASE = PLOT + 2, PLOT + 6       # the CALLs of the row plotter: the main registers (the new image), then the alternates (the old)
SITES = {   # addr: (original, opcode, hook symbol, resume, kind, length)
    COMMIT: ('fdcb0ac6', 0xC3, 'e_mv', COMMIT + 4, 'figure', 4),
    CLEAR: ('210040', 0xC3, 'e_cl', CLEAR + 3, 'clear', 3),
}
INTERIORS = tuple(a + k for a, s in SITES.items() for k in range(1, s[5]))
CMP = list(range(0, 13)) + [14] + list(range(16, 25)) + [26, 27]   # all registers but R, T, MEMPTR
DEAD = 24                       # not-address: stack bytes below SP a hook may leave different (its own calls and pushes)
_HERE = os.path.dirname(os.path.abspath(__file__))
COLOUR_NAMES = {'Lancelot': 'the game\'s own white', 'guards': 'their own colours (2 red, 6 yellow)', 'lives': 'yellow'}


def load_profile():
    return enginekit.load_profile('sir_lancelot')


class Patch:
    name = 'Sir Lancelot figures -> hardware sprites over the XOR figures (altrom, stateless, painter kept)'
    uses_printer_buffer = True          # the game's stack and data live in the printer buffer
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, prof=None, rom_code=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, bytes.fromhex(s[0]), (bytes([s[1]]) + self.syms[s[2]].to_bytes(2, 'little')).ljust(len(s[0]) // 2, b'\0'))
                      for a, s in SITES.items()]
        self.extra_banks = {}

    def apply(self, snap):
        if not is_sir_lancelot(snap):
            raise ValueError('Not the supported Sir Lancelot snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - hwaddr.BANK_SIZE:a - hwaddr.BANK_SIZE + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %d (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - hwaddr.BANK_SIZE:a - hwaddr.BANK_SIZE + len(new)] = new
        n = hwaddr.BANK_SIZE
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.tail_addr = tailplace.FALLBACK      # the game reads 0x5BB5 and more before writing: the tail's place is
        enginekit.restore_tail(self, snap)       # temporary, its bytes are put back before the game starts
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}


# ---------------------------------------------------------------------------------------------
# Next-side state
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self):
        self.nr = {}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.patp = 0
        self.ports = []
        self.sel = 0                    # NextReg select (port 0x243B)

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
        return bool(self.attr[i][3] & 0x80)

    def pixels(self, i, out=None):
        """Ink pixels of a visible 4-bit sprite in ULA coordinates, inside the screen."""
        out = set() if out is None else out
        a0, a1, a2, a3, a4 = self.attr[i]
        if not a3 & 0x80:
            return out
        if not (a3 & 0x40 and a4 & 0x80):
            out.add('not a 4-bit sprite')
            return out
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            p = base + j * 8
            for k in range(8):
                b = self.pat[p + k]
                if b:
                    if b >> 4 and 0 <= y + j < 192:
                        out.add((x + 2 * k, y + j))
                    if b & 15 and 0 <= y + j < 192:
                        out.add((x + 2 * k + 1, y + j))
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


def figure_key(get, ix, sp):
    """The sprite a mover call belongs to, from the record IX and (the lives row) the loop counter on the stack at
    SP+5; None for a record that is not a figure. The game's own layout, read independently of the hook."""
    if ix == PLAYER:
        return 0
    if ix == LIVES:
        n = min(get(LIVES_AT), LIVES_MAX)
        k = n - get(sp + 5)
        return LIVES_ID + k if 0 <= k < LIVES_MAX else None
    d = ix - GUARDS
    if 0 <= d < GUARD_STRIDE * GUARD_N and d % GUARD_STRIDE == 0:
        return 1 + d // GUARD_STRIDE
    return None


# ---------------------------------------------------------------------------------------------
# One event: original and patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get = get
        self.ov = {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.BANK_SIZE:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: alt ROM below 0x4000, site bytes patched."""

    def __init__(self, get, alt, psite):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.romw = alt, psite, 0

    def __getitem__(self, a):
        if a < hwaddr.BANK_SIZE:
            return self.alt[a]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < hwaddr.BANK_SIZE:
            self.romw += 1
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:   # NR 7 reads back the programmed speed in bits 1:0
            return self.ns.nr.get(getattr(self.ns, 'sel', 0), 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _run(sim, stop, limit=300000):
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
    alt[0x2000:hwaddr.BANK_SIZE] = patch.page
    return alt


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def event(patch, pc, get, R, ns, alt, psite):
    """-> (failures, hook T, stack depth the hook used below SP)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop = SITES[pc][3]
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    p = _OvP(get, alt, psite)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    speed = ns.nr.get(hwaddr.NR_TURBO, 0)
    try:
        reached = _run(sp, stop)
    except Exception as x:                     # a broken hook running away (a negative control)
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, 0, 0
    if not reached:
        fl.append('hook did not reach the resume point')
        return fl, 0, 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr.get(hwaddr.NR_TURBO, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(hwaddr.NR_TURBO, 0)))
    if ports != ns.ports[n0:]:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[n0:][:3]))
    del ns.ports[n0:]
    top = sp.registers[12]
    depth = 0
    for a in set(o.ov) | set(p.ov):
        vo = o.ov.get(a, get(a))
        vp = p.ov.get(a, get(a))
        if top - 64 <= a < top and a in p.ov and a not in o.ov:     # below the live SP: the hook's own stack
            depth = max(depth, top - a)
            if top - a > DEAD:
                fl.append('stack used %d bytes below SP' % (top - a))
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    return fl, sp.registers[25] - so.registers[25], depth


def verify(patch, rzx_path, stop=None, every=16, progress=None, collect=0):
    """Replay the RZX on the original (each segment from its own snapshot); an event at every site; the sprite of
    the figure against the pixels its mover call XORed in. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    SITE = {a for a, old, new in patch.sites}
    INTER = set(INTERIORS)
    lo, hi = PLOT_ROW, PLOT_ROW + 16

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.reset()

        def reset(h):
            h.ns = NextState()
            h.cur = None                    # the figure the mover in progress draws
            h.phase = None
            h.new = {}                      # screen address -> the new image's byte, this call
            h.truth = {}                    # key -> pixels of its last call
            h.drawn = set()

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

        def on_write(h, a, v, pc, mem):
            if a in psite:
                h.fail('game wrote a patch site', (a,))
            if h.cur is not None and h.phase == 'new' and lo <= pc < hi and hwaddr.SCREEN <= a <= hwaddr.SCREEN_END:
                d = h.get(a) ^ v                # the plotter XORs the image byte into the screen
                if d:
                    h.new[a] = h.new.get(a, 0) | d

        def before(h, pc):
            if pc == MOVER:
                h.cur = figure_key(h.get, h.R[8] << 8 | h.R[9], h.R[12])
                h.phase, h.new = None, {}
                c['mover calls'] += 1
                if h.cur is None:
                    h.fail('mover call for no known figure', (h.R[8] << 8 | h.R[9],))
            elif pc == OLD_PHASE:
                h.phase = 'old'
            elif pc == NEW_PHASE:
                h.phase = 'new'
            if pc in SITE:
                kind = SITES[pc][4]
                c[kind] += 1
                cnt[pc] += 1
                if pc == COMMIT and h.cur is None:
                    return
                if pc == COMMIT and collect and len(states) < collect and c['figure'] % 41 == 1:
                    states.append((pc, list(h.R), bytes(h.get(a) for a in range(65536))))
                if pc == CLEAR:
                    h.truth.clear()
                    h.drawn.clear()
                    if collect and len(states) < collect + 2:
                        states.append((pc, list(h.R), bytes(h.get(a) for a in range(65536))))
                fl, t, depth = event(patch, pc, h.get, h.R, h.ns, alt, psite)
                c['hook T (28 MHz, patched minus original)'] += t
                c['most stack below SP'] = max(c['most stack below SP'], depth)
                for k in fl:
                    h.fail('%s: %s' % (kind, k))
                if pc == COMMIT:
                    h.phase = None
                    key = h.cur
                    h.drawn.add(key)
                    h.truth[key] = layer_pixels(h.new)
                    got = h.ns.pixels(key)
                    if h.truth[key] != got:
                        h.fail('figure %d != sprite' % key, (sorted(h.truth[key] - got)[:3], sorted(got - h.truth[key], key=str)[:3]))
                    else:
                        c['sprite pixels compared'] += len(got)
                    c['figure checks'] += 1
                    if c['figure'] % every == 0:
                        h.all()
                else:
                    h.all()
            elif pc in INTER:
                cnt[pc] += 1

        def all(h):
            c['sprite set checks'] += 1
            for i in range(128):
                if i in h.drawn:
                    if h.ns.pixels(i) != h.truth[i]:
                        h.fail('sprite %d changed since its figure was drawn' % i)
                elif h.ns.visible(i):
                    h.fail('sprite %d shown for no figure' % i)

    cnt = collections.Counter()
    states = []
    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    return (c, dict(ex), states) if collect else (c, dict(ex))


def expected_sprite(get, key, x_col, rowpix, image):
    """What the figure hook leaves in sprite key: (attributes, 128 pattern bytes). Independent of the hook code."""
    col = get(COLOUR_AT)
    pal = (col & 7) | (8 if col & 0x40 else 0)
    pat = bytearray()
    for r in range(16):
        for cc in range(2):
            v = get(image + 2 * r + cc)
            pat += bytes((0x10 if v & (0x80 >> 2 * k) else 0) | (1 if v & (0x40 >> 2 * k) else 0) for k in range(4))
    x = x_col * 8
    return [(x + 32) & 255, rowpix + 32, pal << 4 | (x + 32) >> 8, 0xC0 | key, 0x80], bytes(pat)


def unit_tests(patch, states):
    """Every figure kind, colour and edge position at the mover hook, from states the recordings reached: registers
    and memory as the original's (event), the sprite as expected_sprite; the clear hook with every sprite shown."""
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    figs = [PLAYER, GUARDS, GUARDS + GUARD_STRIDE, GUARDS + 2 * GUARD_STRIDE, GUARDS + 3 * GUARD_STRIDE]
    figs += [GUARDS + 4 * GUARD_STRIDE, GUARDS - 1, LIVES + 1]            # past the table: no sprite
    for pc, R, mem in [x for x in states if x[0] == COMMIT][:4]:
        sp = R[12]
        for ix in figs + [LIVES] * 12:
            for colour in (0x07, 0x46, 0x02, 0x00):
                for n, (col, row) in enumerate(((0, 0), (31, 191), (13, 100), (5, 7))):
                    m = bytearray(mem)
                    R2 = list(R)
                    R2[8], R2[9] = ix >> 8, ix & 255
                    m[COLOUR_AT] = colour
                    live = ix == LIVES
                    if live:
                        m[LIVES_AT] = 3 + n * 3                 # 3, 6, 9, 12 lives: the row shows at most ten
                        m[sp + 5] = 1 + (len(c) + n) % (m[LIVES_AT] if m[LIVES_AT] < LIVES_MAX else LIVES_MAX)
                    de = hwaddr.SCREEN | (row & 0xC0) << 5 | (row & 7) << 8 | (row & 0x38) << 2 | col
                    R2[4], R2[5] = de >> 8, de & 255
                    ns = NextState()
                    ns.nr[hwaddr.NR_TURBO] = (col + row + n) % 4         # entered at each CPU speed in turn
                    for k in range(NSPR):
                        ns.attr[k] = [9, 9, 0, 0xC0 | k, 0x80]       # shown before: a hidden result must hide it
                    fl, _, _ = event(patch, pc, m.__getitem__, R2, ns, alt, psite)
                    image = R2[6] << 8 | R2[7]
                    key = figure_key(m.__getitem__, ix, sp)
                    bad = list(fl)
                    if key is None:
                        if any(ns.attr[k] != [9, 9, 0, 0xC0 | k, 0x80] for k in range(NSPR)):
                            bad.append('sprite changed for a record that is not a figure')
                    else:
                        want = expected_sprite(m.__getitem__, key, col, row, image)
                        if ns.attr[key] != want[0] or bytes(ns.pat[key * 256:key * 256 + 128]) != want[1]:
                            bad.append('sprite %s, expected %s' % (ns.attr[key], want[0]))
                        if any(ns.attr[k] != [9, 9, 0, 0xC0 | k, 0x80] for k in range(NSPR) if k != key):
                            bad.append('another sprite changed')
                    k = 'figure hook %s' % ('past the table' if key is None else 'lives row' if live else 'sprite')
                    c[k + (' FAIL!' if bad else ' ok')] += 1
                    if bad and c['  example'] < 3:
                        c['  example'] += 1
                        c['  %s ix=%04X colour=%02X: %s' % (k, ix, colour, bad[:2])] += 1
    for pc, R, mem in [x for x in states if x[0] == CLEAR][:4]:
        for n in range(4):
            ns = NextState()
            ns.nr[hwaddr.NR_TURBO] = n
            for k in range(NSPR):
                ns.attr[k] = [9, 9, 0, 0xC0 | k, 0x80]
            fl, _, _ = event(patch, pc, mem.__getitem__, list(R), ns, alt, psite)
            bad = list(fl) + ['sprite %d left shown' % k for k in range(NSPR) if ns.visible(k)]
            c['clear hook' + (' FAIL!' if bad else ' ok')] += 1
            if bad and c['  example'] < 3:
                c['  example'] += 1
                c['  clear hook: %s' % bad[:2]] += 1
    return c


def _broken(patch, sym, new):
    import copy
    q = copy.copy(patch)
    a = patch.syms[sym] - 0x2000
    page = bytearray(patch.page)
    page[a:a + len(new)] = new
    q.page = bytes(page)
    return q


def negative_patches(patch):
    import copy
    no_site = copy.copy(patch)
    no_site.sites = [s for s in patch.sites if s[0] != COMMIT]
    return [('figure hook leaves the CPU at 28 MHz', _broken(patch, 'neg_spd', b'\0\0\0')),
            ('sprites one row low', _broken(patch, 'neg_y', b'\xC6\x21')),
            ('ink lost in the pattern upload', _broken(patch, 'neg_pix', b'\xAF')),
            ('figure hook never shows the sprite', _broken(patch, 'neg_skip', b'\0\0\0')),
            ('lives row figures share a sprite', _broken(patch, 'neg_life', b'\x90\x90')),
            ('room clear leaves the sprites', _broken(patch, 'neg_room', b'\0\0\0')),
            ('clear hook loses a register (H)', _broken(patch, 'neg_disp', b'\x26\x01')),
            ('figure site not applied', no_site)]


class PlainPatch(tailplace.PlainAltrom):
    """The plain build: no hooks, the same tail restore (the game reads memory below the stack before writing it)."""
    uses_printer_buffer = True

    def apply(self, snap):
        self.tail_addr = tailplace.FALLBACK
        enginekit.restore_tail(self, snap)
        self.extra_banks = {self.PAGE // 2: self.page + bytes(8192)}


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = PlainPatch(True)
    zt.convert(z80, plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    bad = enginekit.restored_boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = enginekit.restored_boot_check(spr, z80, patch)
    say('Tail      : %d bytes at 0x%04X put back from the alt ROM before the game starts (tail restore)' % (patch.tail_restore_bytes, patch.tail_addr))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : sir_lancelot (one mover, XOR figures, sprites as an overlay, painter kept)')
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % '; '.join('%s %s' % (k, v) for k, v in COLOUR_NAMES.items()))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=8)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure checks']:
            fails['no figure drawn: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nm, q in negs:
            nc = verify(q, r, stop=min(quick or 1500, 1500))[0]
            if not any(k.endswith('!') for k in nc) and not any(k.endswith('FAIL!') for k in unit_tests(q, states[:5])):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negs})
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d mover calls, %d figure hooks, %d clears, %d figure checks, '
            '%d sprite set checks, %d sprite pixels, most stack below SP %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['mover calls'], c['figure'], c['clear'],
                c['figure checks'], c['sprite set checks'], c['sprite pixels compared'], c['most stack below SP'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
