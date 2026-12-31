"""International Karate (48K karate fighting) - engine 'international_karate': the two fighters as hardware sprites over the game's own scenery (overlay).
Facts and decisions: games/international_karate.md; hooks: asm/international_karate_hooks.asm; sites: docs/sites/international_karate.json.

One composer per frame builds each fighter alone in a private work area (12 bytes x 48 rows, 1 bit a pixel, no mask), ORs it
into a back buffer and the frame routine copies the buffer to the screen. The two stores of the composer (pixels, cell
recolour) are changed to CP (HL): same length and time, the buffer and the screen keep the scenery. The hooks keep each
fighter's placement, and after the visible copy show the work areas as 6 x 3 sprites of 16 x 16 (one colour, the game's own
ink) from the recorded placements; four hooks hide them where the game clears the screen.

The verify runs the game's OWN composer on a copy whose back buffer reads 0 and takes the pixels it stores as the truth of
the frame: the sprites after the commit hook must show exactly those pixels, and the patched composer must leave the
buffers untouched and everything else the original's.
"""
import collections
import copy
import hashlib
import os
import random

from . import enginekit, hooklib, hwaddr, runchecks, sitetable
from .detectors import is_international_karate      # noqa: F401  (the registry's detector)

T = sitetable.load('international_karate')
S = T.site
PLOT, PLOT_W, ATTR_W = S('plotter.entry'), S('plotter.write') + 6, S('attr.writer') + 4
FIG1, FIG2, COMMIT = S('local.fig1.place') + 3, S('local.fig2.place') + 3, S('local.frame.commit') + 2
DRAW1, DRAW2, EOF, COPIER = S('local.fig1.draw'), S('local.fig2.draw'), S('local.end_of_frame'), S('copier.entry')
HIT = S('local.bonus.hit') + 2
CLEARS = (S('screen.clear'), S('local.clear.fill'), S('local.clear.banner'), S('local.clear.title'))
W1, W2 = S('local.work.fighter1'), S('local.work.fighter2')
FLAGS, IMG1, IMG2 = S('local.var.draw_flags'), S('local.var.image1'), S('local.var.image2')
FLIP1, FLIP2 = S('local.var.flip1'), S('local.var.flip2')
BUFP, BUFA = S('local.buffer.pixels'), S('local.buffer.attrs')
SCRATCH, TAIL = S('scratch.area'), S('start.tail')
SCRATCH_SIZE = 0x4FD                    # not-address: the hooks' RAM (state, keys, the four expansion tables) from scratch.area
BUF_OFF = 0x3800                        # not-address: the back buffer lies this far above the screen
BUF_LEN, ATTR_LEN = 4096, 512           # not-address: bytes of the two buffers
WORK_W, WORK_H = 12, 48                 # not-address: a fighter's work area, bytes across and rows
NSPR = 36                               # not-address: sprites used, 18 a fighter
ROM_ORG = 0x386E
ALT_PAGE = 24
ROM_PAGE = hwaddr.BANK_SIZE // 2
ROM = hwaddr.BANK_SIZE
DEAD = 96                               # stack bytes below SP a hook may leave different
CMP = hooklib.CMP                       # every register but R: the game reads no R (no LD A,R in its code)
HOOKS = {FIG1: ('e_p1', 'place 1', 'local.fig1.place', 3), FIG2: ('e_p2', 'place 2', 'local.fig2.place', 3),
         COMMIT: ('e_commit', 'commit', 'local.frame.commit', 2), HIT: ('e_hit', 'bonus hit', 'local.bonus.hit', 2),
         CLEARS[0]: ('e_clr0', 'clear', 'screen.clear', 0), CLEARS[1]: ('e_clr1', 'clear', 'local.clear.fill', 0),
         CLEARS[2]: ('e_clr2', 'clear', 'local.clear.banner', 0), CLEARS[3]: ('e_clr3', 'clear', 'local.clear.title', 0)}
STOPS = {FIG1: DRAW1, FIG2: DRAW2, COMMIT: EOF, PLOT: COPIER, HIT: HIT + 3}
STOPS.update({c: c + 3 for c in CLEARS})
INTERIORS = {a + k: a for a in HOOKS if a != HIT for k in (1, 2)}      # HIT: three instructions of one byte, no jump into them
LOOSE = ((BUFP, BUFP + BUF_LEN), (BUFA, BUFA + ATTR_LEN))
COLOUR_NOTE = ('both fighters black: the game paints every figure cell ink 0 (black), whatever the scenery paper, '
               'and the sprites keep exactly that; the cells under a fighter now keep the scenery ink')
COMMIT_AT = (1, 25, 60, 120, 250, 500, 900, 1400)       # not-address: commit counts at which a state is kept


def load_profile():
    return enginekit.load_profile('international_karate')


class Patch:
    name = 'International Karate fighters -> hardware sprites over the game\'s own scenery (altrom, state in scratch RAM)'
    hook_page_data = b''
    uses_printer_buffer = True           # a fighter's work area starts in the printer buffer

    def __init__(self, prof=None, rom_code=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.tail_addr = TAIL
        self.max_tail = 256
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
        self.sites = [(PLOT_W, b'\x77', b'\xBE'), (ATTR_W, b'\x77', b'\xBE')]      # LD (HL),A -> CP (HL)
        for a, (sym, _k, name, off) in HOOKS.items():
            self.sites.append((a, T.expected(name)[off:off + 3], bytes((0xCD,)) + self.syms[sym].to_bytes(2, 'little')))
        self.extra_banks = {}

    def apply(self, snap):
        if not is_international_karate(snap):
            raise ValueError('Not the supported International Karate snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        if any(ram[SCRATCH - hwaddr.BANK_SIZE:SCRATCH - hwaddr.BANK_SIZE + SCRATCH_SIZE]):
            raise ValueError('scratch.area is not empty in this snapshot')
        sites = []
        for a, old, new in self.sites:
            cur = bytes(ram[a - hwaddr.BANK_SIZE:a - hwaddr.BANK_SIZE + len(new)])
            if old is not None and cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
            sites.append((a, cur, new))
        for a, old, new in sites:
            ram[a - hwaddr.BANK_SIZE:a - hwaddr.BANK_SIZE + len(new)] = new
        n = hwaddr.BANK_SIZE
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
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
        self.scratch = bytearray(SCRATCH_SIZE)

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


def fighter_pixels(get, work, pos):
    """The ink pixels of the work area drawn with its top-left byte at the back buffer address pos: {(x, y)} on the screen.
    The independent model of what a fighter shows (the verify proves it against the game's own composer)."""
    x0, y0 = screen_xy(pos - BUF_OFF)
    out = set()
    for r in range(WORK_H):
        for k in range(WORK_W):
            v = get(work + WORK_W * r + k)
            for n in range(8):
                x, y = x0 + 8 * k + n, y0 + r
                if v & (0x80 >> n) and 0 <= x < 256 and 0 <= y < 192:
                    out.add((x, y))
    return out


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


class _Zero(_Ov):
    """The game's own memory with the back buffer reading 0: the pixels a composer stores are then the figures alone."""

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if BUFP <= a < BUFP + BUF_LEN:
            return 0
        return self.get(a)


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
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            return self.ns.nr.get(self.ns.sel, 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _run(sim, stop, limit=700000):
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


def _psite(patch):
    return {a + k: v for a, _old, new in patch.sites for k, v in enumerate(new)}


def event(patch, pc, get, R, ns, alt, psite, loose=(), shown=None):
    """The original from the site to the resume point, and the patched code to the same point, from the same state.
    shown: {address: byte} where the patched machine's screen differs (no fighter in it).
    -> (failures, hook T minus the original's, original overlay, patched overlay)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop = STOPS[pc]
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    p = _OvP(get, alt, psite, ns)
    p.ov.update(shown or {})
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    speed = ns.nr.get(7, 0)
    try:
        reached = _run(sp, stop)
    except Exception as x:                     # a broken hook running away (a negative control)
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, 0, o, p
    if not reached:
        fl.append('hook did not reach the resume point')
        return fl, 0, o, p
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
    for a, v in (shown or {}).items():
        if p.ov.get(a) == v:
            del p.ov[a]
    top = sp.registers[12]
    for a in sorted(set(o.ov) | set(p.ov)):
        if any(lo <= a < hi for lo, hi in loose):
            continue
        vo = o.ov.get(a, get(a))
        vp = p.ov.get(a, get(a))
        if top - DEAD <= a < top and (a in p.ov or a in o.ov):     # dead stack below the live SP
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    return fl, sp.registers[25] - so.registers[25], o, p


def truth_layer(get, R):
    """What the game's own composer stores for this frame: run it from its entry on a copy whose back buffer reads 0.
    -> ({screen address: bits}, None) or (None, reason)."""
    from .simpool import machine
    Sim = _rw()
    z = _Zero(get)
    sim = machine(Sim, z, list(R), 't')
    sim.set_tracer(_Ports(ports=[]))
    if not _run(sim, COPIER):
        return None, 'truth run did not finish'
    return {a - BUF_OFF: v for a, v in z.ov.items() if BUFP <= a < BUFP + BUF_LEN and v}, None


def sprite_failures(ns, truth, label=''):
    """The sprites of the engine against the pixel set truth: -> failures."""
    fl = []
    prob = []
    got = {}
    for i in range(NSPR):
        got.update(ns.pixels(i, prob))
    for i in range(NSPR, 128):
        if ns.visible(i):
            fl.append('%ssprite %d shown' % (label, i))
    if set(got) != truth:
        fl.append('%ssprites != figure pixels (missing %s, extra %s)' % (
            label, sorted(truth - set(got))[:3], sorted(set(got) - truth)[:3]))
    if set(got.values()) - {0}:
        fl.append('%spalette offsets %s, expected 0' % (label, sorted(set(got.values()))))
    fl += ['%s%s' % (label, m) for m in prob[:2]]
    return fl


# ---------------------------------------------------------------------------------------------------------------
# Verify: the recording, an event at every composer, commit and clear
# ---------------------------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, progress=None, collect=0):
    """Replay the RZX on the original (each segment from its own snapshot). At the composer: the patched composer against
    the original's (registers, memory, the buffers untouched) and the game's own pixels of both fighters (the truth).
    At the commit: the patched hook against the original's call, and the sprites against the truth. At each clear: the
    hook against the displaced instruction, every sprite hidden. -> (Counter, examples[, states])."""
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
            h.reset()

        def reset(h):
            h.ns = NextState()
            h.truth, h.clean = None, None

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
            if SCRATCH <= a < SCRATCH + SCRATCH_SIZE:
                h.fail('game wrote the hooks RAM', (a,))

        def before(h, pc):
            if pc in INTER:
                cnt[pc] += 1
            elif pc == PLOT:
                h.composer()
            elif pc == COMMIT:
                h.commit()
            elif pc in CLEARS:
                h.clear(pc)
            elif pc == HIT:
                h.hit()

        def composer(h):
            c['composer'] += 1
            layer, why = truth_layer(h.get, h.R)
            if layer is None:
                h.truth = None
                h.fail('composer: ' + why)
                return
            h.truth = layer_pixels(layer)
            h.clean = {a: h.get(a + BUF_OFF) for a in layer}       # what the patched build's screen has there after the copy
            fl, t, o, p = event(patch, PLOT, h.get, h.R, h.ns, alt, psite, loose=LOOSE)
            c['hook T (28 MHz, patched minus original)'] += t
            for k in fl:
                h.fail('composer: ' + k)
            if any(lo <= a < hi for a in p.ov for lo, hi in LOOSE):
                h.fail('composer: the patched composer stored into a buffer', (sorted(p.ov)[0],))
            for a, v in o.ov.items():                # the original's buffer is the clean buffer ORed with the figure layer
                if BUFP <= a < BUFP + BUF_LEN and v != h.get(a) | layer.get(a - BUF_OFF, 0):
                    h.fail('composer: original buffer is not clean OR the figure layer', (a,))
                    break
            c['figure pixels (composer truth)'] += len(h.truth)

        def commit(h):
            c['commit'] += 1
            if collect and len(states) < collect and c['commit'] in COMMIT_AT:
                states.append((list(h.R), bytes(h.get(a) for a in range(65536)), h.ns.copy()))
            fl, t, _o, _p = event(patch, COMMIT, h.get, h.R, h.ns, alt, psite)
            c['hook T (28 MHz, patched minus original)'] += t
            c['hook T commit'] += t
            for k in fl:
                h.fail('commit: ' + k)
            if h.truth is None:
                h.fail('commit: no composer truth for this frame')
                return
            for k in sprite_failures(h.ns, h.truth):
                h.fail('commit: ' + k)
            c['sprite pixels compared'] += len(h.truth)
            n = len(h.ns.shown())
            c['sprites on show'] += n
            c['most sprites on show'] = max(c['most sprites on show'], n)
            c['frames with a figure'] += bool(h.truth)
            h.truth = None

        def hit(h):
            c['bonus hit tests'] += 1
            if h.clean is None:
                h.fail('bonus hit: no composer truth for this frame')
                return
            fl, t, o, _p = event(patch, HIT, h.get, h.R, h.ns, alt, psite, shown=h.clean)
            c['hook T (28 MHz, patched minus original)'] += t
            for k in fl:
                h.fail('bonus hit: ' + k)
            at = h.R[7] + 256 * h.R[6]
            both = h.get(at) + h.get(at + 1) & 255
            c['bonus hits'] += bool(both)
            c['bonus hits by a fighter alone'] += bool(both) and not sum(h.clean.get(a, h.get(a)) for a in (at, at + 1)) & 255

        def clear(h, pc):
            c['clear'] += 1
            if h.ns.shown():
                c['clears with sprites on show'] += 1
            fl, t, _o, _p = event(patch, pc, h.get, h.R, h.ns, alt, psite)
            c['hook T (28 MHz, patched minus original)'] += t
            for k in fl:
                h.fail('clear: ' + k)
            for i in h.ns.shown():
                h.fail('clear: sprite %d left shown' % i)
                break

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    for a in INTER:
        if cnt[a]:
            c['jump into a patched instruction (%04X)!' % a] += 1
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------------------------
# Unit tests: placements and poses the recording does not reach, every hook at four CPU speeds
# ---------------------------------------------------------------------------------------------------------------

POS = ((0, 0), (20, 144), (4, 96), (7, 100), (13, 17), (0, 144), (20, 0), (10, 63), (11, 64), (9, 127), (3, 128), (19, 137))


def buf_addr(xb, line):
    """The back buffer address of the byte at byte column xb, pixel line (screen layout + BUF_OFF)."""
    return hwaddr.SCREEN + ((line & 0xC0) << 5) + ((line & 7) << 8) + ((line & 0x38) << 2) + xb + BUF_OFF


def image(rng, kind):
    """A work area's 576 bytes: kind 0 random, 1 blocks of random zero/ink, 2 all ink, 3 one pixel, 4 empty, 5 first and last block"""
    b = bytearray(WORK_W * WORK_H)
    if kind == 0:
        for i in range(len(b)):
            b[i] = rng.randrange(256) if rng.random() < 0.5 else 0
    elif kind == 1:
        for by in range(3):
            for bx in range(6):
                if rng.random() < 0.55:
                    for r in range(16):
                        for k in range(2):
                            b[(16 * by + r) * WORK_W + 2 * bx + k] = rng.randrange(1, 256)
    elif kind == 2:
        b[:] = b'\xff' * len(b)
    elif kind == 3:
        b[WORK_W * (WORK_H - 1) + WORK_W - 1] = 1
    elif kind == 5:
        b[0] = 0x80
        b[-1] = 0x01
    return bytes(b)


def run_commit(patch, alt, psite, st, ns, flags, pos1, pos2, img1, img2, ptr=(0x1701, 0x1702), flip=(0, 0), speed=0):
    """The commit hook from the state st with these placements and work areas. -> (failures, memory bytearray)."""
    R, mem, _ns = st
    m = bytearray(mem)
    m[W1:W1 + len(img1)], m[W2:W2 + len(img2)] = img1, img2
    m[FLAGS] = flags
    m[IMG1], m[IMG1 + 1], m[IMG2], m[IMG2 + 1] = ptr[0] & 255, ptr[0] >> 8, ptr[1] & 255, ptr[1] >> 8
    m[FLIP1], m[FLIP2] = flip
    ns.scratch[0:2] = pos1.to_bytes(2, 'little')
    ns.scratch[2:4] = pos2.to_bytes(2, 'little')
    ns.nr[7] = speed
    R2 = list(R)
    R2[24] = COMMIT
    fl, _t, _o, _p = event(patch, COMMIT, m.__getitem__, R2, ns, alt, psite)
    get = m.__getitem__
    want = set()
    if flags & 1:
        want |= fighter_pixels(get, W1, pos1)
    if flags & 2:
        want |= fighter_pixels(get, W2, pos2)
    return list(fl) + sprite_failures(ns, want), m


def hit_cases(patch, states, alt, psite, rng, per=3):
    """The bonus round's hit test at places in, round and off the fighters (both, either, none on show; any scenery): the hook on the clean screen
    against the game's own instructions on a screen with the fighters in it, put there by fighter_pixels. -> Counter"""
    c = collections.Counter()
    for st in states[:per]:
        for flags in (1, 2, 3, 0):
            for kind in ('random', 'full', 'line'):
                mem, ns = bytearray(st[1]), st[2].copy()
                pos = [buf_addr(rng.randrange(0, 21), rng.randrange(64, 145)) for _ in (0, 1)]
                for k, w in enumerate((W1, W2)):
                    mem[w:w + WORK_W * WORK_H] = bytes(
                        {'random': rng.choice((0, rng.randrange(256))), 'full': 0xFF, 'line': 0x18 if i // WORK_W % 8 == 0 else 0}[kind]
                        for i in range(WORK_W * WORK_H))
                    ns.scratch[2 * k], ns.scratch[2 * k + 1] = pos[k] & 255, pos[k] >> 8
                ns.scratch[11] = flags                           # V_FLAGS
                ns.nr[7] = rng.randrange(4)
                ink = set()
                for k, w in enumerate((W1, W2)):
                    if flags >> k & 1:
                        ink |= fighter_pixels(mem.__getitem__, w, pos[k])
                clean = {}
                for y in range(64, 192):
                    for x in range(32):
                        a = buf_addr(x, y) - BUF_OFF
                        clean[a] = rng.choice((0, 0, 0, rng.randrange(256)))
                        mem[a] = clean[a] | sum(0x80 >> n for n in range(8) if (8 * x + n, y) in ink)
                near = [(x0 + dx, y0 + dy) for x0, y0 in ((p & 31, screen_xy(p - BUF_OFF)[1]) for p in pos) for dx in (-2, -1, 0, 5, 10, 11, 12)
                        for dy in (-8, -1, 0, 20, 40, 47, 48)]
                for x, y in rng.sample(near, 16) + [(rng.randrange(31), rng.randrange(64, 192)) for _ in range(4)]:
                    if not (0 <= x < 31 and 64 <= y < 192):
                        continue
                    a = buf_addr(x, y) - BUF_OFF
                    R = list(st[0])
                    R[24], R[6], R[7], R[0] = HIT, a >> 8, a & 255, mem[a]
                    fl = event(patch, HIT, mem.__getitem__, R, ns, alt, psite, shown={k: v for k, v in clean.items() if v != mem[k]})[0]
                    c['bonus hit cases' if not fl else 'bonus hit case FAIL!'] += 1
                    if fl and c['  example'] < 4:
                        c['  example'] += 1
                        c['  bonus hit: %s' % str((flags, kind, x, y, fl[:2]))[:200]] += 1
    return c


def unit_tests(patch, states, neg=True, per=3):
    """Every hook from captured states: the commit with both, either or no fighter at the edges of the play area, random and
    full and empty work areas, the pose cache (hit, change), four CPU speeds; the placement hooks with any HL; the clear
    hooks with every sprite shown. Expected results come from fighter_pixels (independent of the hook's code)."""
    c = collections.Counter()
    alt = _alt(patch)
    psite = _psite(patch)
    rng = random.Random(1969)
    st_list = [s for s in states if s[0][24] == COMMIT][:per]
    # the site bytes the patch writes
    ok = all(dict(((a, new)) for a, _o, new in patch.sites).get(a) == bytes((0xCD,)) + patch.syms[sym].to_bytes(2, 'little')
             for a, (sym, _k, _n, _o) in HOOKS.items())
    c['site bytes' + (' ok' if ok else ' FAIL!')] += 1
    k = 0
    for n, st in enumerate(st_list):
        for (xa, la), (xb, lb) in zip(POS, POS[3:] + POS[:3]):
            k += 1
            flags = (3, 1, 2, 0, 3, 3, 1, 2)[k % 8]
            kinds = (rng.randrange(6), rng.randrange(6))
            i1, i2 = image(rng, kinds[0]), image(rng, kinds[1])
            p1, p2 = buf_addr(xa, la), buf_addr(xb, lb)
            ns = st[2].copy()
            ns.ports = []
            for i in range(128):                                       # whatever was shown before must go or be replaced
                ns.attr[i] = [9, 9, 0, 0xC0 | (i & 63), 0x80 | (i & 64)] if i < NSPR else [0] * 5
            speed = k % 4
            ptr = (0x1000 + k * 7, 0x1400 + k * 11)
            bad, m = run_commit(patch, alt, psite, st, ns, flags, p1, p2, i1, i2, ptr, (k & 1, 0), speed)
            c['commit miss' + (' FAIL!' if bad else ' ok')] += 1
            if bad and c['  example'] < 4:
                c['  example'] += 1
                c['  commit miss flags=%d at %s/%s: %s' % (flags, (xa, la), (xb, lb), str(bad[:2])[:200])] += 1
            # the same poses again, other places: the pose cache must keep the patterns right
            q1, q2 = buf_addr(xb, la), buf_addr(xa, lb)
            bad, m = run_commit(patch, alt, psite, st, ns, 3, q1, q2, i1, i2, ptr, (k & 1, 0), (speed + 1) % 4)
            c['commit hit' + (' FAIL!' if bad else ' ok')] += 1
            if bad and c['  example'] < 4:
                c['  example'] += 1
                c['  commit hit: %s' % str(bad[:2])[:200]] += 1
            # fighter 1 changes pose (new pointer, new picture), fighter 2 keeps its: only the first is rebuilt
            j1 = image(rng, (kinds[0] + 1) % 6)
            bad, m = run_commit(patch, alt, psite, st, ns, 3, p1, p2, j1, i2, (ptr[0] + 2, ptr[1]), (k & 1, 0), speed)
            c['commit changed pose' + (' FAIL!' if bad else ' ok')] += 1
            if bad and c['  example'] < 4:
                c['  example'] += 1
                c['  commit changed pose: %s' % str(bad[:2])[:200]] += 1
            # the mirror flag alone changes the pose
            bad, m = run_commit(patch, alt, psite, st, ns, 3, p1, p2, i2, i2, (ptr[0] + 2, ptr[1]), (1 - (k & 1), 0), speed)
            c['commit mirrored pose' + (' FAIL!' if bad else ' ok')] += 1
            if bad and c['  example'] < 4:
                c['  example'] += 1
                c['  commit mirrored pose: %s' % str(bad[:2])[:200]] += 1
    # the placement hooks keep HL and run the game's drawing routine
    for pc in (FIG1, FIG2):
        for n, st in enumerate(st_list):
            for hl in (BUFP, BUFP + BUF_LEN - 1, buf_addr(4, 96), buf_addr(20, 136), BUFP + 0x2BCD):
                R2 = list(st[0])
                R2[24] = pc
                R2[6], R2[7] = hl >> 8, hl & 255
                ns = st[2].copy()
                ns.nr[7] = n % 4
                fl, _t, _o, _p = event(patch, pc, st[1].__getitem__, R2, ns, alt, psite)
                at = 0 if pc == FIG1 else 2
                bad = list(fl)
                if bytes(ns.scratch[at:at + 2]) != hl.to_bytes(2, 'little'):
                    bad.append('placement not kept')
                c['place hook' + (' FAIL!' if bad else ' ok')] += 1
                if bad and c['  example'] < 4:
                    c['  example'] += 1
                    c['  place hook: %s' % str(bad[:2])[:160]] += 1
    # the clear hooks with every sprite shown

    def run(pc, st, speed):
        ns = st[2].copy()
        ns.ports = []
        for i in range(128):
            ns.attr[i] = [40, 40, 0, 0xC0 | (i & 63), 0x80 | (i & 64)]
        ns.nr[7] = speed
        R2 = list(st[0])
        R2[24] = pc
        fl, _t, _o, _p = event(patch, pc, st[1].__getitem__, R2, ns, alt, psite)
        return fl, [i for i in ns.shown() if i < NSPR]

    cc = hooklib.hide_cases(st_list, {pc: 'clear %d' % i for i, pc in enumerate(CLEARS)}, run)
    c.update(cc)
    c.update(hit_cases(patch, st_list, alt, psite, rng, per))
    return c


def _broken(patch, sym, new):
    q = copy.copy(patch)
    a = patch.syms[sym] - ROM_PAGE
    page = bytearray(patch.page)
    page[a:a + len(new)] = new
    q.page = bytes(page)
    return q


def _drop(patch, *addrs):
    q = copy.copy(patch)
    q.sites = [s for s in patch.sites if s[0] not in addrs]
    return q


def negative_patches(patch):
    return [('hook leaves the CPU at 28 MHz', _broken(patch, 'neg_spd', b'\xF1\x00\x00\x00')),
            ('sprites one row low', _broken(patch, 'neg_y', b'\xC6\x21')),
            ('sprites one pixel right', _broken(patch, 'neg_x', b'\x11\x21\x00')),
            ('wrong palette offset', _broken(patch, 'neg_pal', b'\xF6\x10\x00')),
            ('ink lost in the pattern upload', _broken(patch, 'neg_ink', b'\xAF')),
            ('patterns never rebuilt', _broken(patch, 'neg_build', b'\x00\x00\x00')),
            ('pose cache ignores the low byte of the pointer', _broken(patch, 'neg_key', b'\x00\x00')),
            ('hide loop does not select the sprite', _broken(patch, 'neg_hide', b'\x00\x00\x00')),
            ('clears leave the sprites', _broken(patch, 'neg_clr', b'\x00\x00\x00')),
            ('commit hook loses registers (HL, DE swapped)', _broken(patch, 'neg_reg', b'\xD1\xE1')),
            ('hit test without the fighters (1.0)', _drop(patch, HIT)),
            ('hit test forgets fighter 2', _broken(patch, 'neg_two', b'\xCB\x59')),
            ('hit test one column wide of the work area', _broken(patch, 'neg_col', b'\xFE\x0D')),
            ('hit test does not add the two bytes', _broken(patch, 'neg_sum', b'\xA3')),
            ('pixel store not neutralised', _drop(patch, PLOT_W)),
            ('cell recolour not neutralised', _drop(patch, ATTR_W)),
            ('placement of fighter 1 not kept', _drop(patch, FIG1)),
            ('placement of fighter 2 not kept', _drop(patch, FIG2)),
            ('commit site not applied', _drop(patch, COMMIT)),
            ('screen.clear site not applied', _drop(patch, CLEARS[0])),
            ('fill clear site not applied', _drop(patch, CLEARS[1])),
            ('banner clear site not applied', _drop(patch, CLEARS[2])),
            ('title clear site not applied', _drop(patch, CLEARS[3]))]


# ---------------------------------------------------------------------------------------------------------------
# The whole run
# ---------------------------------------------------------------------------------------------------------------

def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : international_karate (one composer, two fighters from private work areas as 6 x 3 sprites each, over the scenery)')
    plain = os.path.join(str(out), name + '.nex')
    conv = zt.convert(str(z80), plain, TAIL, True, quiet=True)
    bad = check(plain, str(z80), None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(str(out), name + '_sprites.nex')
    conv = zt.convert(str(z80), spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, str(z80), patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    say('Tail      : start-up tail at the start.tail site (%04X), proven untouched in the recording' % TAIL)
    ok = not bad and not bad2
    say('Colours   : %s' % COLOUR_NOTE)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=len(COMMIT_AT))
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['commit'] or not c['sprite pixels compared']:
            fails['no figure sprite compared: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nm, q in negs:
            nc = verify(q, r, stop=min(quick or 1500, 1500))[0]
            if not any(k.endswith('!') for k in nc) and not any(k.endswith('FAIL!') for k in unit_tests(q, states, neg=False, per=1)):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negs})
        runchecks.measured(runchecks.RUN, 'commits compared with the game\'s own composer pixels', c['commit'],
                           sum(v for k, v in c.items() if k.endswith('!')))
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        ok = ok and not fails
        fr = max(c['frames'], 1)
        add = c['hook T (28 MHz, patched minus original)']
        say('Pace      : hooks add %d T at the 28 MHz clock over %d frames (%.0f T a frame, about %.0f T at 3.5 MHz; the frame is 69888 T, '
            'the game ran 464K T per figure frame), commit %.0f T each' % (
                add, fr, add / fr, add / fr / 8, c['hook T commit'] / max(1, c['commit'])))
        say('Verify    : %s  %d frames, %d segments, %d composer runs, %d commits, %d clears (%d with sprites on show), %d sprite pixels '
            'compared, most sprites %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['composer'], c['commit'], c['clear'],
                c['clears with sprites on show'], c['sprite pixels compared'], c['most sprites on show'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
