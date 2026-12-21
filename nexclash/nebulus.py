"""Nebulus (Hewson Consultants, 1987, 48K) - engine 'nebulus': the moving figures as hardware sprites over the game's
own screen (overlay). Facts and decisions: games/nebulus.md; hooks: asm/nebulus_hooks.asm; places: docs/sites/nebulus.json.

Each frame the game redraws the whole tower, then plots the objects (IX = slot) and Pogo straight to the screen with a
masked plot that walks the image with SP. Every game byte and screen write stays the original's. Two hooks sit on
LD (sp.save),SP / DI just before each stack plot and put sprites exactly over the figure, made from the same image
words: solid inside the game's own mask (ink pixels in the cell's ink, mask pixels without ink in the cell's paper: the
outline the original clears round each figure, on by default), transparent outside it; the tower-redraw hook hides them
all. The verify runs the game's own plot on a copy whose screen reads 0 (the pixels it sets: ink) and on one whose
screen reads 0xFF (the pixels it clears: the mask without ink) as the truth of each call: the sprites after the hook
must show exactly those pixels, in those two palette entries.
"""
import collections
import copy
import hashlib
import json
import os

from . import figoutline, hooklib, hwaddr, runchecks, sitetable, tailplace, visiblecheck

T = sitetable.load('nebulus')
S = T.site
OBJ, POGO, TOWER = S('local.object.stack_plot'), S('local.pogo.stack_plot'), S('local.tower.redraw')
OBJ_END, POGO_END = S('local.object.plot_end'), S('local.pogo.plot_end')
WAIT, WAIT_TO = S('local.wait.sprites_off'), S('local.wait.keys')
IRQ = S('irq.handler')
SLOT0 = S('local.slot.first')
ROM_ORG = 0x386E                                     # not-address: the alt ROM image's free area
ALT_PAGE = 24
NSLOT, NSPR = 5, 24                                  # not-address: object slots, sprites used
CLASS, LAST_GROUP, POGO_GROUP = 36, 16, 20          # not-address: IX+36 depth class; groups of the last slot and Pogo
POGO_ROWS = 20                                       # not-address: Pogo's rows
SITES = {   # addr: (hook symbol, resume point, kind, bytes patched, truth stop)
    OBJ: ('h_obj', OBJ + 5, 'object', 5, OBJ_END),
    POGO: ('h_pogo', POGO + 5, 'pogo', 5, POGO_END),
    TOWER: ('h_tower', TOWER + 5, 'tower', 5, None),
    WAIT: ('sprites_off', WAIT_TO, 'wait', 3, None),       # a CALL: the hook goes on at the CALL's target
}
HIDES = ('tower', 'wait')                            # the kinds that turn every figure sprite off
INTERIORS = tuple(a + k for a, s in SITES.items() for k in range(1, s[3]))
SEQUELS = {OBJ + 4: OBJ, POGO + 4: POGO, TOWER + 2: TOWER}     # the displaced pair's 2nd instruction: reached in flow
CMP = hooklib.CMP_R                                  # every register, R included (the game reads R: 0xA4AF)
DEAD = 64                                            # not-address: stack bytes below SP a hook may leave different
VIS_METHOD = ('attribute writes of every plot event, original and hook build, over the cells each figure\'s pixels '
              'show in (the replay)')
VIS_ZERO = ('the plotters 0xB636 / 0xB74D store pixels only: a figure takes the tower cell\'s colour, so no cell ever holds '
            'a figure colour, in the original either')
PAL = {'each figure': 'the colours the original shows it in at that plot: its cell\'s ink, and its cell\'s paper for the '
                     'mask surround (the box\'s first corner cell with an ink other than black, else the top-left), palette '
                     'offset = sprite group / 4, entry 1 ink, 2 paper'}
NO_OUTLINE = b'\x1E\x00\x00\x00'                     # LD E,0 / NOP NOP at neg_ol: no paper pixel
COLTAB = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)


def cell_colour(get, R, pc):
    """The Next colours (RRRGGGBB) (ink, paper) of the cell a plot's figure shows in, as the hooks pick it."""
    x0, y0 = screen_xy(R[4] << 8 | R[5])
    if pc == POGO:
        x0, w, rows = (x0, 4, POGO_ROWS) if R[3] & 4 else (x0 + 8, 2, POGO_ROWS)
    else:
        w, rows = R[3], 2 * R[2]
    y1 = min(((y0 + rows - 1) & 0xFF), 191) if (y0 + rows - 1) & 0xFF < 192 else 191
    c0 = 31 if x0 > 255 else x0 >> 3
    c1 = min((c0 + w - 1) & 0xFF, 31) if (c0 + w - 1) & 0xFF < 32 else 31
    at = lambda y, c: get(hwaddr.ATTR + (y >> 3) * 32 + c)
    cells = [at(y0, c0), at(y0, c1), at(y1, c0), at(y1, c1)]
    a = next((v for v in cells if v & 7), cells[0])
    return COLTAB[(a & 7) | (a >> 3 & 8)], COLTAB[(a >> 3 & 7) | (a >> 3 & 8)]


def is_nebulus(snap):
    """The detector: the unpatched game's bytes at every named site (machine included)."""
    return T.accepts(snap)


def load_profile():
    from . import enginekit
    return enginekit.load_profile('nebulus')


class Patch:
    name = 'Nebulus figures -> hardware sprites over the game\'s own pixels (altrom, stateless)'
    hook_page_data = b''
    uses_printer_buffer = True           # the printer buffer is read before it is written (A0): no tail there,
    keep_printer_buffer = True           # and the stub puts the snapshot's bytes back after NEXLOAD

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
        if self.regblock + 20 + 100 > 0x3D00:        # not-address: the end of the ROM's free area
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 120]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, _old(a, s[3]), ((b'\xcd' if s[2] == 'wait' else b'\xc3') +
                                          self.syms[s[0]].to_bytes(2, 'little')).ljust(s[3], b'\0')) for a, s in SITES.items()]
        self.extra_banks = {}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Nebulus patch expects the 48K snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                                  # the converter's snapshot has no machine field: a 48K view
            machine = '48K'
            memory = bytes(n) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Nebulus dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.tail_place = None
        tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}


def _old(addr, length):
    name = {OBJ: 'local.object.stack_plot', POGO: 'local.pogo.stack_plot', TOWER: 'local.tower.redraw',
            WAIT: 'local.wait.sprites_off'}[addr]
    return T.expected(name)[:length]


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
        self.sel = 0
        self.vis = [0, 0, 0]
        self.patn = 0
        self.pal = {}                                    # pattern bytes uploaded (the blitter evaluation)                             # attribute cells a plot wrote: original, patched; cells checked

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if reg == 0x41:                                  # palette value: the sprite palette, index NR 0x40 (auto-increment)
            i = self.nr.get(0x40, 0)
            self.pal[i] = val
            if not self.nr.get(0x43, 0) & 0x80:
                self.nr[0x40] = (i + 1) & 0xFF
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:                          # not-address: the sprite pattern port
            self.pat[self.patp % hwaddr.BANK_SIZE] = val
            self.patp += 1
            self.patn += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80)

    def pixels(self, i, out=None, val=1):
        """Pixels of index val (1 ink, 2 paper) of a visible 4-bit sprite in ULA coordinates, inside the 256 x 192 screen;
        any other non-zero index is reported as 'index N'."""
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
                            if v == val:
                                out.add((xx, y + j))
                            elif v not in (1, 2):
                                out.add('index %d' % v)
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


def group_of(pc, ix, get):
    """The sprite group (first sprite) of a plot, in the game's draw order (NR 0x15 = 1: the higher number is on top):
    the slot of depth class c (IX+36, drawn 3 first by 0x9013) 4 * (3 - c), the last slot (0x902B) 16, Pogo 20 (drawn
    last, in front); None for a record that is no slot or a class above 3."""
    if pc == POGO:
        return POGO_GROUP
    d = ix - SLOT0
    if d == NSLOT - 1:
        return LAST_GROUP
    if not 0 <= d < NSLOT - 1:
        return None
    c = get((ix + CLASS) & 0xFFFF)
    return 4 * (3 - c) if c <= 3 else None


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
    """The game's memory with the screen reading 0 (the truth run)."""

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if hwaddr.SCREEN <= a <= hwaddr.ATTR_END:
            return 0
        return self.get(a)


class _Full(_Zero):
    """The game's memory with the screen's pixels reading 0xFF (the truth run of the mask)."""

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if hwaddr.SCREEN <= a <= hwaddr.SCREEN_END:
            return 0xFF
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
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:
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
    return {a + k: v for a, _old_b, new in patch.sites for k, v in enumerate(new)}


def event(patch, pc, get, R, ns, alt, psite):
    """-> (failures, hook T (patched minus original)). The patched hook changes ns (the Next's state)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop = SITES[pc][1]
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
    bad = []

    def watch(Rg):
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
    attr = lambda ov: sum(1 for a in ov if hwaddr.ATTR <= a <= hwaddr.ATTR_END)
    ns.vis[0] += attr(o.ov)
    ns.vis[1] += attr(p.ov)
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        vo = o.ov.get(a, get(a))
        vp = p.ov.get(a, get(a))
        if top - DEAD <= a < top and (a in p.ov or a in o.ov):          # dead stack below the live SP
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    return fl, sp.registers[25] - so.registers[25]


def truth(get, R, pc):
    """What the game's own plot stores for this call: run it from the site up to the plot's end on a copy whose screen
    reads 0 (the pixels it sets: ink) and on one whose screen reads 0xFF (the pixels it clears: inside the mask, no ink),
    inside the figure's box. -> (ink pixel set, paper pixel set) (None if a run did not finish)."""
    from .simpool import machine
    scr = R[4] << 8 | R[5]
    x0, y0 = screen_xy(scr)
    if pc == POGO:
        rows, w = POGO_ROWS, 4                           # bytes 0-3: the shifted form's mask reaches 0 and 3, its ink 1-2
    else:
        rows, w = 2 * R[2], R[3]
    box = lambda p: x0 <= p[0] < x0 + 8 * w and y0 <= p[1] < y0 + rows
    out = []
    for cls in (_Zero, _Full):
        z = cls(get)
        sim = machine(_rw(), z, list(R), 't')
        sim.set_tracer(_Ports(ports=[]))
        if not _run(sim, SITES[pc][4], limit=100000):    # not-address: instruction budget of one plot
            return None
        if cls is _Zero:
            layer = {a: v for a, v in z.ov.items() if hwaddr.SCREEN <= a <= hwaddr.SCREEN_END and v}
        else:
            layer = {a: ~v & 0xFF for a, v in z.ov.items() if hwaddr.SCREEN <= a <= hwaddr.SCREEN_END and v != 0xFF}
        out.append({p for p in layer_pixels(layer) if box(p)})
    return out[0], out[1] - out[0]


def check_event(patch, pc, get, R, ns, alt, psite, truths):
    """One site hit: the hook against the original's code, then the sprites against the truth. truths: first sprite
    of a group -> pixel set its sprites must show (updated here). -> (failures, hook T)."""
    kind = SITES[pc][2]
    before = [list(a) for a in ns.attr]
    fl, t = event(patch, pc, get, R, ns, alt, psite)
    if kind in HIDES:
        truths.clear()
        if any(ns.visible(i) for i in range(NSPR)):
            fl.append('sprites left shown after the %s hook\'s hide' % kind)
        return fl, t
    g = group_of(pc, R[8] << 8 | R[9], get)
    if g is None:
        if ns.attr != before:
            fl.append('a plot of no slot changed the sprites')
        return fl, t
    want = truth(get, R, pc)
    if want is None:
        return fl + ['truth run did not finish'], t
    truths[g] = want
    ns.vis[2] += len({(x >> 3, y >> 3) for x, y in want[0]})          # the visible colour cells this figure shows in
    for v, part, what in ((1, want[0], 'ink'), (2, want[1], 'mask surround (paper)')):
        got = set()
        for i in range(g, g + 4):
            ns.pixels(i, got, v)
        if got != part:
            fl.append('sprites != plotter %s pixels (missing %s, extra %s)' % (
                what, sorted(part - got)[:3], sorted(got - part, key=str)[:3]))
    pal = g // 4
    for i in range(g, g + 4):
        if ns.visible(i) and ns.attr[i][2] >> 4 != pal:
            fl.append('sprite %d palette offset %d, expected %d' % (i, ns.attr[i][2] >> 4, pal))
    for k, want_c, what in zip((1, 2), cell_colour(get, R, pc), ('figure colour', 'surround (paper) colour')):
        if ns.pal.get(pal * 16 + k) != want_c:
            fl.append('%s %s, the original shows it in %02X' % (what, ns.pal.get(pal * 16 + k), want_c))
    for i in range(128):
        if not g <= i < g + 4 and ns.attr[i] != before[i]:
            fl.append('a sprite of another group changed (%d)' % i)
            break
    return fl, t


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX on the original; an event at every site: the patched hook against the original's code (registers,
    memory, ports, speed) and the sprites against the plot's own pixels; before each tower redraw every group still
    shows what its last plot drew. -> (Counter, examples[, states])."""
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
            h.fr = collections.Counter()
            h.iret = False

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            for k, v in h.fr.items():                   # the worst frame's hook cost (the blitter evaluation)
                c['worst frame %s (report)' % k] = max(c['worst frame %s (report)' % k], v)
            h.fr = collections.Counter()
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
            prev, h.prev = getattr(h, 'prev', None), pc
            if pc == IRQ:                               # the IM 2 handler ran: its RET may land inside a displaced pair
                h.iret = True
            if pc in INTER:
                cnt[pc] += 1
                if SEQUELS.get(pc) != prev:
                    if pc in SEQUELS and h.iret and h.get(prev) in (0xC9, 0xED):     # an interrupt between LD (nn),SP
                        c['interrupt taken between the displaced pair (report: the hook has the same boundary)'] += 1
                        h.iret = False                  # and DI, back by the handler's RET: the hook runs the same pair
                    else:
                        h.fail('jump into a patched instruction', (pc,))
                return
            if pc not in SITES:
                return
            kind = SITES[pc][2]
            c[kind] += 1
            cnt[pc] += 1
            if collect and sum(1 for s in states if s[0] == pc) < (4 if kind not in HIDES else 2) and c[kind] % 37 == 1:
                states.append((pc, list(h.R), bytes(h.get(a) for a in range(65536))))
            if kind in HIDES:
                h.all()
                h.last = -1
            else:                                       # depth: each plot of a frame in front of the ones before it
                g = group_of(pc, h.R[8] << 8 | h.R[9], h.get)
                if g is not None:
                    if g <= getattr(h, 'last', -1):
                        h.fail('depth: a later plot behind an earlier one', (g, h.last))
                    h.last = g
                    c['depth order checks'] += 1
            n0 = h.ns.patn
            fl, t = check_event(patch, pc, h.get, h.R, h.ns, alt, psite, h.truths)
            c['hook T (28 MHz, patched minus original)'] += t
            c['hook T %s (report)' % kind] += t
            c['pattern bytes %s (report)' % kind] += h.ns.patn - n0
            h.fr['hook T'] += t
            h.fr['pattern bytes'] += h.ns.patn - n0
            h.fr['%s calls' % kind] += 1
            for k in fl:
                h.fail('%s: %s' % (kind, k))
            if kind not in HIDES:
                c['sprite pixels compared'] += sum(len(v) for v in h.truths.values()) and 1

        def all(h):
            c['sprite set checks'] += 1
            for g in range(0, NSPR, 4):
                want = h.truths.get(g, (set(), set()))
                for v in (1, 2):
                    got = set()
                    for i in range(g, g + 4):
                        h.ns.pixels(i, got, v)
                    if got != want[v - 1]:
                        h.fail('group %d changed or shown for no figure' % g)
            for i in range(NSPR, 128):
                if h.ns.visible(i):
                    h.fail('sprite %d shown' % i)
            scr = 0
            for g in range(0, NSPR, 4):                  # a report: sprite ink the ULA no longer shows (a later plot's mask)
                for x, y in h.truths.get(g, ((),))[0]:
                    a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3
                    if not h.get(a) >> (7 - (x & 7)) & 1:
                        scr += 1
            c['sprite pixels over no ULA ink at the redraw (report)'] += scr

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    c['visible colour cells checked'] = h.ns.vis[2]
    c['visible colour cells a converted plot wrote (figure colour)'] = h.ns.vis[1]
    c['visible colour cells the original plot wrote'] = h.ns.vis[0]
    for a in SITES:
        if not cnt[a]:
            c['site not reached by the recording (unit-tested): %04X' % a] += 1
    return (c, dict(ex), states) if collect else (c, dict(ex))


def unit_tests(patch, states, neg=True):
    """Every site from states the recording reached, at all four speeds: the plots for every slot (and a record that
    is no slot), every width and row count, edge positions, Pogo's two forms; the tower hook with every sprite shown."""
    c = collections.Counter()
    alt = _alt(patch)
    psite = _psite(patch)
    shown = [[9, 9, 0, 0xC0 | (k >> 1), 0x80 | (k & 1) << 6] for k in range(128)]

    def one(pc, mem, R2, label, speed):
        ns = NextState()
        ns.nr[7] = speed
        for k in range(128):
            ns.attr[k] = list(shown[k])
        fl, _t = check_event(patch, pc, mem.__getitem__, R2, ns, alt, psite, {})
        c[label + (' FAIL!' if fl else ' ok')] += 1
        if fl and c['  example'] < 4:
            c['  example'] += 1
            c['  %s: %s' % (label, fl[:2])] += 1

    n = 0
    for pc, R, mem in [s for s in states if s[0] == OBJ][:3]:
        for ix in [SLOT0 + k for k in range(NSLOT)] + [SLOT0 + NSLOT]:
            for w, b in ((1, 8), (2, 4), (2, 8), (3, 8)):
                for scr in (hwaddr.SCREEN, hwaddr.SCREEN + 0x0E7, hwaddr.SCREEN + 0x101D, R[4] << 8 | R[5]):
                    R2 = list(R)
                    R2[8], R2[9] = ix >> 8, ix & 255
                    R2[2], R2[3] = b, w
                    R2[4], R2[5] = scr >> 8, scr & 255
                    one(pc, bytearray(mem), R2, 'object hook', n % 4)
                    n += 1
    for pc, R, mem in [s for s in states if s[0] == POGO][:3]:
        for cf in (0, 4, 0xFB, 0xFF):
            for scr in (hwaddr.SCREEN, hwaddr.SCREEN + 0x0E7, hwaddr.SCREEN + 0x081D, R[4] << 8 | R[5]):
                R2 = list(R)
                R2[3] = cf
                R2[4], R2[5] = scr >> 8, scr & 255
                one(pc, bytearray(mem), R2, 'pogo hook', n % 4)
                n += 1
    for pc, R, mem in [s for s in states if s[0] == TOWER][:2]:
        for speed in hooklib.CLOCKS:
            one(pc, bytearray(mem), list(R), 'tower hook', speed)
    waits = [s for s in states if s[0] == WAIT][:2]
    for pc, R, mem in waits or [(WAIT, s[1][:24] + [WAIT] + s[1][25:], s[2]) for s in states if s[0] == TOWER][:2]:
        for speed in hooklib.CLOCKS:                     # a tower state moved to the site when the recording ran no wait
            one(WAIT, bytearray(mem), list(R), 'wait hook' + ('' if waits else ' (tower state)'), speed)
    return c


def _broken(patch, sym, new):
    q = copy.copy(patch)
    a = patch.syms[sym] - 0x2000
    page = bytearray(patch.page)
    page[a:a + len(new)] = new
    q.page = bytes(page)
    return q


def negative_patches(patch):
    no_obj = copy.copy(patch)
    no_obj.sites = [s for s in patch.sites if s[0] != OBJ]
    return [('object hook loses IY', _broken(patch, 'neg_ob', b'\x00\x00')),
            ('Pogo shifted form one byte right', _broken(patch, 'neg_pg', b'\x3E\x08')),
            ('pattern bytes lost in the upload', _broken(patch, 'neg_px', b'\x00\x00')),
            ('outline missing (mask surround left see-through)', _broken(patch, 'neg_ol', NO_OUTLINE)),
            ('surround colour not written (paper entry left as before)', _broken(patch, 'neg_pp', b'\x00\x00\x00')),
            ('Pogo shifted form read as plain words (surround cut)', _broken(patch, 'SHF', bytes((0, 2, 4, 6, 1, 3, 5, 7)))),
            ('tower hook leaves sprites', _broken(patch, 'neg_hall', b'\x00\x00\x00')),
            ('wait hook leaves sprites', _broken(patch, 'neg_wo', b'\x00\x00\x00')),
            ('colour not written (palette entry left as before)', _broken(patch, 'neg_cl', b'\x00\x00\x00')),
            ('Pogo behind the objects (group 0)', _broken(patch, 'neg_pd', b'\xFD\x36\x05\x00')),
            ('object site not applied', no_obj)]


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(str(out), name + '.nex')
    conv = zt.convert(str(z80), plain, None, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, str(z80), None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(str(out), name + '_sprites.nex')
    conv = zt.convert(str(z80), spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = tailplace.boot_check(spr, str(z80), patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    say(tailplace.line(patch.tail_place))
    # the NXC option 'No figure outlines' (nexclash/figoutline): the same hooks with the mask surround left transparent
    # (paper = 0 in getb), the default build keeps it
    nol = Patch()
    page = bytearray(nol.page)
    k = nol.syms['neg_ol'] - 0x2000
    page[k:k + 4] = NO_OUTLINE
    nol.page = bytes(page)
    nofile = os.path.join(str(out), name + '_nooutline.nex')
    zt.convert(str(z80), nofile, None, True, quiet=True, patch=nol, keep_printer_buffer=True)
    bad3 = tailplace.boot_check(nofile, str(z80), nol)
    say('No outline: %s  %s  boot %s (NXC option: %s)' % (os.path.basename(nofile), md5(nofile),
                                                          'OK' if not bad3 else 'MISMATCH %s' % str(bad3[:3])[:200], figoutline.MENU))
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': os.path.basename(spr), 'plain': os.path.basename(plain),
                   'toggles': figoutline.toggle(os.path.basename(nofile))}, f, indent=1)
    return not bad and not bad2 and not bad3, patch


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : nebulus (masked stack plots overlaid by sprites, hidden at the tower redraw)')
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % '; '.join('%s: %s' % kv for kv in PAL.items()))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=1)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['object'] or not c['pogo'] or not c['sprite pixels compared']:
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
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        vis = (c['visible colour cells checked'], c['visible colour cells a converted plot wrote (figure colour)'],
               c['visible colour cells the original plot wrote'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, vis[0], vis[1], vis[2], '' if vis[2] else VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d (%s)' % (
            VIS_METHOD, vis[0], vis[1], vis[2], VIS_ZERO if not vis[2] else 'figure-coloured cells'))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d object plots, %d Pogo plots, %d tower redraws, %d sprite set checks, '
            '%d sprite pixels over no ULA ink (report), hook T %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['object'], c['pogo'], c['tower'],
                c['sprite set checks'], c['sprite pixels over no ULA ink at the redraw (report)'],
                c['hook T (28 MHz, patched minus original)'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('Cost      : %s; worst frame %d T, %d pattern bytes (T at 28 MHz inside the hooks: / 8 for 3.5 MHz time)' % (
            '; '.join('%s %d calls, %.2f a frame (worst %d), %d T a call, %d pattern bytes a call' % (
                k, c[k], c[k] / max(c['frames'], 1), c['worst frame %s calls (report)' % k],
                c['hook T %s (report)' % k] // max(c[k], 1), c['pattern bytes %s (report)' % k] // max(c[k], 1))
                for k in ('object', 'pogo', 'tower', 'wait')),
            c['worst frame hook T (report)'], c['worst frame pattern bytes (report)']))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
