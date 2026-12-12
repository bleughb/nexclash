"""Who Dares Wins II (48K) - engine 'who_dares_wins_ii': the moving figures as hardware sprites with the colour clash
removed. Facts and decisions: games/who_dares_wins_ii.md; hooks: asm/who_dares_wins_ii_hooks.asm; places:
docs/sites/who_dares_wins_ii.json.

The game draws every figure with one OR plotter (plotter.entry: pixels ORed into the screen, then the ink of the cells
under the figure painted) and its shots with a 2 x 2 XOR dot (local.plot.dot). It never reads the screen for its own
logic, so the hooks REPLACE both routines: the figure is shown on up to four 16 x 16 sprites (a group of four per object
slot, one group for the player), the screen keeps the scenery in its own colours. The tile-redraw erase stays the game's.
The verify runs the game's OWN plotter on a copy whose screen reads 0 and takes the pixels it stores as the truth of each
call: the sprites after the hook must show exactly those pixels (inside the 256 x 192 screen).
"""
import collections
import copy
import os

from . import hwaddr, runchecks, sitetable
from .detectors import is_who_dares_wins_ii      # noqa: F401  (the registry's detector)

T = sitetable.load('who_dares_wins_ii')
S = T.site
PLOT, DOT, ERASE_ONLY, ERASE, DEAD_SITE = S('plotter.entry'), S('local.plot.dot'), S('local.erase.only'), S('local.erase.entry'), S('local.slot.dead')
CLEAR, SCROLL, RESET, MESSAGE = S('screen.clear'), S('local.map.scroll'), S('local.slots.reset'), S('local.message.entry')
SLOT0 = S('local.slot.first')
FIGTAB = S('figure.table')
ROM_ORG = 0x386E                                     # not-address: the alt ROM image's free area
ALT_PAGE = 24
TAIL_ADDR = hwaddr.PRINTER_BUFFER
NSLOT, PLAYER_BASE, NSPR = 18, 72, 76                # not-address: object slots, the player's first sprite, sprites used
DRAW_RET = 0xC5F1                                    # not-address: the dispatcher's return address of the dot's draw
SELFMOD = 0xD665                                     # not-address: the plotter's self-modified operand (dead between calls)
PAL = {0: 'bright white (ink class 0, and figures drawn with no ink)', 1: 'bright cyan (ink class 1)', 2: 'bright red (ink class 2)'}
SITES = {   # addr: (opcode, hook symbol, resume point (None = the return address), kind, bytes patched)
    PLOT: (0xC3, 'h_plot', None, 'plot', 3),
    DOT: (0xC3, 'h_dot', None, 'dot', 5),
    ERASE_ONLY: (0xC3, 'h_erase', ERASE, 'erase', 3),
    DEAD_SITE: (0xC3, 'h_dead', DEAD_SITE + 4, 'dead', 4),
    CLEAR: (0xC3, 'h_clr', CLEAR + 3, 'clear', 3),
    SCROLL: (0xC3, 'h_scr', SCROLL + 3, 'clear', 3),
    RESET: (0xC3, 'h_rst', RESET + 4, 'clear', 4),
    MESSAGE: (0xC3, 'h_msg', MESSAGE + 3, 'clear', 3),
}
INTERIORS = tuple(a + k for a, s in SITES.items() for k in range(1, s[4]))
CMP = list(range(0, 13)) + [14] + list(range(16, 25)) + [26, 27]   # all registers but R, T, MEMPTR
CMP_TAIL = [8, 9, 12, 14, 24]                       # the plotters end the caller's routine: IX, SP, I, PC (the rest is dead)
DEAD = 40                                            # not-address: stack bytes below SP a hook may leave different


def load_profile():
    from . import enginekit
    return enginekit.load_profile('who_dares_wins_ii')


class Patch:
    name = 'Who Dares Wins II figures -> hardware sprites, no clash (altrom, stateless)'

    def __init__(self, prof=None, rom_code=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.tail_addr = TAIL_ADDR
        self.max_tail = 256
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:                  # not-address: the end of the ROM's free area
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, (bytes([s[0]]) + self.syms[s[1]].to_bytes(2, 'little')).ljust(s[4], b'\0')) for a, s in SITES.items()]
        self.extra_banks = {}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Who Dares Wins II patch expects the 48K snapshot')
        if not is_who_dares_wins_ii(snap):
            raise ValueError('Not the supported Who Dares Wins II snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        if any(ram[TAIL_ADDR - hwaddr.SCREEN:TAIL_ADDR - hwaddr.SCREEN + 256]):
            raise ValueError('printer buffer is not empty in this snapshot (tail site)')
        for a, new in self.sites:
            ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
        snap.banks[5] = bytes(ram[0:hwaddr.BANK_SIZE])
        snap.banks[2] = bytes(ram[hwaddr.BANK_SIZE:2 * hwaddr.BANK_SIZE])
        snap.banks[0] = bytes(ram[2 * hwaddr.BANK_SIZE:3 * hwaddr.BANK_SIZE])
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}      # not-address: the alt ROM image's bank, 8K page + pad


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch



# ---------------------------------------------------------------------------------------------
# The Next's side
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self):
        self.nr = {}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)           # the sprite pattern memory is 16K
        self.patp = 0
        self.ports = []
        self.sel = 0                                     # NextReg select (port 0x243B)

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:                          # not-address: the sprite pattern port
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
        """Ink pixels of a visible 4-bit sprite in ULA coordinates, inside the 256 x 192 screen (the sprite clip window)."""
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
                    for xx, v in ((x + 2 * k, b >> 4), (x + 2 * k + 1, b & 15)):
                        if v and 0 <= xx < 256 and 0 <= y + j < 192:
                            out.add((xx, y + j))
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
        if a >= hwaddr.SCREEN:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _Zero(_Ov):
    """The game's own memory with the screen and the background copy reading 0 (the truth run)."""

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if hwaddr.SCREEN <= a <= hwaddr.ATTR_END:
            return 0
        return self.get(a)


class _OvP(_Ov):
    """The patched machine: alt ROM below 0x4000, site bytes patched."""

    def __init__(self, get, alt, psite):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.romw = alt, psite, 0

    def __getitem__(self, a):
        if a < hwaddr.SCREEN:
            return self.alt[a]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < hwaddr.SCREEN:
            self.romw += 1
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:   # NR 7 reads back the programmed speed (bits 1:0)
            return self.ns.nr.get(getattr(self.ns, 'sel', 0), 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _run(sim, stop, limit=300000, watch=None):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        if watch is not None:
            watch(R)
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


def _psite(patch):
    return {a + k: v for a, new in patch.sites for k, v in enumerate(new)}




def group_of(ix):
    """The sprite group (first sprite = 4 * group) of the object whose record is IX: the slot's, else the player's."""
    d = ix - SLOT0
    return d if 0 <= d < NSLOT else NSLOT


def group_sprites(g):
    return range(4 * g, 4 * g + 4)


# ---------------------------------------------------------------------------------------------
# One event: original and patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------

def event(patch, pc, get, R, ns, alt, psite):
    """-> (failures, hook T (patched minus original)). The patched hook changes ns (the Next's state)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    kind = SITES[pc][3]
    stop = SITES[pc][2]
    if stop is None:
        stop = get(R[12]) | get(R[12] + 1) << 8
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
    speed = ns.nr.get(7, 0)
    sp0 = R[12]
    iy, ir = (R[10], R[11]), R[13]
    bad = []

    def watch(Rg):                                       # interrupt safety after every hook instruction
        if ((Rg[10], Rg[11]) != iy and kind not in ('plot', 'dot')) or Rg[13] != ir:
            bad.append('IY or I changed inside the hook')
        if Rg[12] < sp0 - DEAD:
            bad.append('hook used more than %d bytes of stack' % DEAD)
    try:
        reached = _run(sp, stop, watch=watch)
    except Exception as x:                               # a broken hook running away (a negative control)
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, 0
    if not reached:
        fl.append('hook did not reach the resume point')
        return fl, 0
    fl += sorted(set(bad))
    for i in (CMP_TAIL if kind in ('plot', 'dot') else CMP):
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
    if kind in ('plot', 'dot') and any(hwaddr.SCREEN <= a <= hwaddr.ATTR_END for a in p.ov):
        fl.append('the patched figure routine wrote the screen or the attributes')
    for a in set(o.ov) | set(p.ov):
        vo = o.ov.get(a, get(a))
        vp = p.ov.get(a, get(a))
        if top - DEAD <= a < top and (a in p.ov or a in o.ov):          # dead stack below the live SP
            continue
        if kind in ('plot', 'dot') and (hwaddr.SCREEN <= a <= hwaddr.ATTR_END or a == SELFMOD):
            continue                                     # the figure's pixels, its ink painting and its scratch operand: the sprites replace them
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    return fl, sp.registers[25] - so.registers[25]


def truth(get, R):
    """What the game's own plotter stores for this call: run it from the state R on a copy whose screen reads 0 and
    take the pixels it leaves. -> pixel set (None if the run did not finish)."""
    from .simpool import machine
    z = _Zero(get)
    sim = machine(_rw(), z, list(R), 't')
    sim.set_tracer(_Ports(ports=[]))
    sp = R[12]
    ret = get(sp) | get(sp + 1) << 8
    Rg, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not (Rg[24] == ret and Rg[12] == sp + 2):
        ops[mem[Rg[24]]]()
        n += 1
        if n > 100000:                                   # not-address: instruction budget of one plot
            return None
    layer = {a: v for a, v in z.ov.items() if hwaddr.SCREEN <= a <= hwaddr.SCREEN + 0x17FF and v}
    return {p for p in layer_pixels(layer) if p[0] < 256}


def check_event(patch, pc, get, R, ns, alt, psite, truths):
    """One site hit: the hook against the original's code, then the sprites against the truth. truths: group -> pixel
    set the sprites must show (updated here). -> (failures, hook T)."""
    kind = SITES[pc][3]
    before = [list(a) for a in ns.attr]
    fl, t = event(patch, pc, get, R, ns, alt, psite)
    ix = R[8] << 8 | R[9]
    g = group_of(ix)
    if kind in ('plot', 'dot'):
        ret = get(R[12]) | get(R[12] + 1) << 8
        draw = kind == 'plot' or ret == DRAW_RET
        want = set()
        if draw:
            want = truth(get, R)
            if want is None:
                return fl + ['truth run did not finish'], t
            if kind == 'plot':                           # the game's own spill: a figure at the right edge wraps its last byte
                rec = FIGTAB + 4 * (R[0] & 0x7F)         # onto the left edge of a lower row; sprites show the figure's box only
                x0, y0, w, rows = 2 * R[4], R[5], get(rec + 3), get(rec + 2)
                want = {p for p in want if x0 <= p[0] < x0 + 8 * w and y0 <= p[1] < y0 + rows}
        if kind == 'dot' and not 0 <= ix - SLOT0 < NSLOT:
            want = set()
        truths[g] = want
        got = set()
        for i in group_sprites(g):
            ns.pixels(i, got)
        if got != want:
            fl.append('sprites != plotter pixels (missing %s, extra %s)' % (sorted(want - got)[:3], sorted(got - want, key=str)[:3]))
        pal = (3 if R[0] & 0x80 else R[3] & 3) if kind == 'plot' else 0
        for i in group_sprites(g):
            if ns.visible(i) and ns.attr[i][2] >> 4 != pal:
                fl.append('sprite %d palette offset %d, expected %d' % (i, ns.attr[i][2] >> 4, pal))
        for i in range(128):
            if i not in group_sprites(g) and ns.attr[i] != before[i]:
                fl.append('a sprite of another group changed (%d)' % i)
                break
    elif kind in ('erase', 'dead'):
        if g == NSLOT:
            return fl, t                                 # not a slot: the hook leaves every sprite as it is
        truths[g] = set()
        if any(ns.visible(i) for i in group_sprites(g)):
            fl.append('the slot\'s sprites are still shown')
    else:
        truths.clear()
        if any(ns.visible(i) for i in range(NSPR)):
            fl.append('sprites left shown')
    return fl, t


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, every=8):
    """Replay the RZX on the original; an event at every site: the patched hook against the original's code (registers,
    memory, ports, speed) and the sprites against the plotter's own pixels. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    psite = _psite(patch)
    INTER = set(INTERIORS)
    states = []
    cnt = collections.Counter()

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.ns = NextState()
            h.truths = {}
            h.frame_t = 0

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if h.frame_t:
                c['frame hook T max'] = max(c['frame hook T max'], h.frame_t)
                h.frame_t = 0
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

        def before(h, pc):
            if pc in INTER:
                cnt[pc] += 1
                return
            if pc not in SITES:
                return
            kind = SITES[pc][3]
            c[kind] += 1
            cnt[pc] += 1
            if collect and len(states) < collect and (pc != PLOT or c['plot'] % 53 == 1) and \
                    sum(1 for s in states if s[0] == pc) < (3 if pc == PLOT else 2):
                states.append((pc, list(h.R), bytes(h.get(a) for a in range(65536))))
            fl, t = check_event(patch, pc, h.get, h.R, h.ns, alt, psite, h.truths)
            c['hook T (28 MHz, patched minus original)'] += t
            h.frame_t += t
            for k in fl:
                h.fail('%s: %s' % (kind, k))
            if kind in ('plot', 'dot'):
                c['sprite pixels compared'] += sum(len(v) for v in h.truths.values()) and 1
            if c['plot'] + c['dot'] and (c['plot'] + c['dot']) % every == 0:
                h.all()

        def all(h):
            c['sprite set checks'] += 1
            for g in range(NSLOT + 1):
                got = set()
                for i in group_sprites(g):
                    h.ns.pixels(i, got)
                if got != h.truths.get(g, set()):
                    h.fail('group %d changed or shown for no figure' % g)
            for i in range(NSPR, 128):
                if h.ns.visible(i):
                    h.fail('sprite %d shown' % i)

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    for a in SITES:
        if not cnt[a]:
            c['site not reached by the recording (unit-tested): %04X' % a] += 1
    return (c, dict(ex), states) if collect else (c, dict(ex))


def unit_tests(patch, states):
    """The figure hook for every figure number, ink class, position edge and object, the dot (draw and erase), the
    erase-only, dead and hide-all hooks, from states the recording reached: the same checks as the replay."""
    c = collections.Counter()
    alt = _alt(patch)
    psite = _psite(patch)
    shown = [[9, 9, 0, 0xC0 | (k >> 1), 0x80 | (k & 1) << 6] for k in range(128)]
    ids = [i for i in range(128) if 0xD000 <= _img(states, i) < 0xF000] if states else []   # not-address: image data lies in 0xD000-0xEFFF; the ids with real images

    def one(pc, mem, R2, label):
        ns = NextState()
        ns.nr[7] = (R2[3] + R2[5]) % 4
        for k in range(128):
            ns.attr[k] = list(shown[k])
        tr = {}
        fl, _t = check_event(patch, pc, mem.__getitem__, R2, ns, alt, psite, tr)
        c[label + (' FAIL!' if fl else ' ok')] += 1
        if fl and c['  example'] < 4:
            c['  example'] += 1
            c['  %s: %s' % (label, fl[:2])] += 1

    plots = [s for s in states if s[0] == PLOT]
    for pc, R, mem in plots[:3]:
        for ix in (SLOT0, SLOT0 + 5, SLOT0 + NSLOT - 1, 0xC15C, 0xC160):   # not-address: the player's direction-table records
            for n, i in enumerate(ids):
                m = bytearray(mem)
                R2 = list(R)
                R2[8], R2[9] = ix >> 8, ix & 255
                R2[0] = i | (0x80 if n % 5 == 0 else 0)
                R2[3] = n % 3
                R2[4], R2[5] = (0, 1, 2, 3, 60, 100, 109)[n % 7], (0, 8, 100, 150, 160, 24)[n % 6]
                one(pc, m, R2, 'figure hook')
    for pc, R, mem in [s for s in states if s[0] == DOT][:2]:
        for ret in (DRAW_RET, 0xC956, 0xC9A6):   # not-address: the dot's two erase callers
            for ix in (SLOT0, SLOT0 + 7, 0xC15C):   # not-address: a slot and a player record
                for d, e in ((0, 0), (3, 7), (127, 183), (60, 101)):   # a dot has no spill: the edges are fine
                    m = bytearray(mem)
                    m[R[12]], m[R[12] + 1] = ret & 255, ret >> 8
                    R2 = list(R)
                    R2[8], R2[9] = ix >> 8, ix & 255
                    R2[4], R2[5] = d, e
                    one(pc, m, R2, 'dot hook %s' % ('draw' if ret == DRAW_RET else 'erase'))
    base = (plots or states)[0]
    for pc, (op, sym, res, kind, ln) in SITES.items():     # every other site, from a state the recording reached (the hooks read IX only)
        if kind in ('plot', 'dot'):
            continue
        for ix in (SLOT0, SLOT0 + 9, SLOT0 + 17, 0xC15C):   # not-address: slots and a player record
            R2 = list(base[1])
            R2[8], R2[9], R2[24] = ix >> 8, ix & 255, pc
            one(pc, bytearray(base[2]), R2, '%s hook (%04X)' % (kind, pc))
    return c


def _img(states, i):
    pc, R, mem = [s for s in states if s[0] == PLOT][0]
    return mem[FIGTAB + 4 * i] | mem[FIGTAB + 4 * i + 1] << 8


def _broken(patch, sym, new):
    q = copy.copy(patch)
    a = patch.syms[sym] - 0x2000
    page = bytearray(patch.page)
    page[a:a + len(new)] = new
    q.page = bytes(page)
    return q


def negative_patches(patch):
    no_dot = copy.copy(patch)
    no_dot.sites = [s for s in patch.sites if s[0] != DOT]
    return [('figure hook leaves the CPU at 28 MHz', _broken(patch, 'neg_ps', b'\x00')),
            ('dot hook keeps the slot\'s other sprites', _broken(patch, 'neg_dh', b'\x00')),
            ('pattern lost in the upload', _broken(patch, 'neg_px', b'\xAF')),
            ('map scroll hook loses its displaced instruction', _broken(patch, 'neg_dsp', b'\x21')),
            ('hide-all leaves sprites', _broken(patch, 'neg_hall', b'\x00\x00\x00')),
            ('dot site not applied', no_dot)]


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : who_dares_wins_ii (OR plotter and XOR dot replaced by sprites, no clash)')
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % '; '.join('%d %s' % kv for kv in PAL.items()))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=12)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nm, q in negs:
            nc = verify(q, r, stop=min(quick or 2500, 2500))[0]
            if not any(k.endswith('!') for k in nc) and not any(k.endswith('FAIL!') for k in unit_tests(q, states)):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negs})
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d plots, %d dots, %d erase-only, %d dead, %d hide-all, %d sprite set checks, '
            'hook T max per frame %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['plot'], c['dot'], c['erase'], c['dead'], c['clear'],
                c['sprite set checks'], c['frame hook T max'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
