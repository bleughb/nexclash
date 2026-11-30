"""Dynamite Dan II - Dr. Blitzen and the Islands of Arcanum (Mirrorsoft, 1986, 48K) - engine 'dynamite_dan_2':
Dan as overlay hardware sprites. Facts and decisions: games/dynamite_dan_2.md; hooks: asm/dynamite_dan_2_hooks.asm.

Dan's plot is inline in 30957 (31796-31883): his 3 x 4 cell block, graphic DE (column-major, 3 x 32 bytes) at row H,
column L, is written as background XOR graphic (31857), ORed into BRIGHT cells (31906, the pixel collision test),
and left out of cells with black ink on a coloured paper (pipes and pillars in front) and below the clip row
(23550). Cells of attribute 0 are painted 69 first (31835); any other ink shows him in that colour: the clash.
The game reads his pixels and attributes back, so the ULA stays the original's and two sets of four 4-bit sprites
cover his ink (bright cyan): e_dan (31796) shows the new image beside the old, e_ring (31883) hides the old and runs
the ring of cleared cells (32091-32132) at 28 MHz, which repays e_dan's time. Room set-up (27904), Dan's background
put back (32232) and the game-over fade (27798) hide both sets. Enemies, Blitzen, bombs and the ray paint their own
attribute first (the cell printer 26930, 33711): they keep their colours and stay on the ULA.
"""
import collections
import hashlib
import json
import os

ROM_ORG = 0x386E
HPAGE = 21                      # z80tonex.STUB_PAGE_HI: hook_page_data, mapped at 0x0000 inside e_dan / e_ring
ALT_PAGE = 24
RECORD = 'dynamite_dan_2'
DAN_POS, CLIP = 23529, 23550
GFX_BG = (0x66A0, 0x6700)       # the background under Dan (the plot's XOR source)
SCREEN = (0x4000, 0x5800)
MIMG, CUR = 0x0400, 0x0480      # hook page: the masked image, the set shown last
CYAN = 0x1F                     # sprite palette index 1: bright cyan, the owner's colour for Dan (as Dynamite Dan)
_HERE = os.path.dirname(os.path.abspath(__file__))

SITES = {   # addr: (original, hook symbol, resume, kind)
    31796: ('01a066', 'e_dan', 31799, 'plot'),
    31883: ('c35b7d', 'e_ring', None, 'ring'),          # resume: the caller of 30957 (the RET at 32132)
    27904: ('21d95b', 'e_room', 27907, 'room'),
    32232: ('11a066', 'e_bg', 32235, 'background'),
    27798: ('210000', 'e_rst', 27801, 'restart'),
}
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
HIDES = {27904: 'room', 32232: 'background', 27798: 'restart'}
CMP = list(range(0, 24)) + [26, 27]             # hooklib.CMP_R: every register with R (15); not T, MEMPTR
LOOP = 27826                                    # the main loop's pass head


def _profile_path():
    return os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '.json')


def load_profile():
    return json.load(open(_profile_path()))


def is_dynamite_dan_2(snap):
    try:
        sg = load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine != '48K' or not sg.get('bytes'):
        return False
    sig = bytes.fromhex(sg['bytes'])
    a = int(sg['addr'])
    return bytes(snap.memory[a:a + len(sig)]) == sig


def tables():
    """T0..T3 (the hook page's first 1K): source byte b -> 4-bit pattern byte k (pixels 7-2k, 6-2k; 1 = ink)."""
    out = bytearray(1024)
    for k in range(4):
        for b in range(256):
            out[256 * k + b] = (0x10 if b & (0x80 >> 2 * k) else 0) | (1 if b & (0x40 >> 2 * k) else 0)
    return bytes(out)


def _rom_page(code):
    from .build import rom48
    rom = rom48()
    if any(b != 0xFF for b in rom[ROM_ORG:ROM_ORG + len(code) + 20]):
        raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
    page = bytearray(rom[0x2000:0x4000])
    page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
    return bytes(page)


class PlainPatch:
    """The plain .nex: no hooks; Sinclair's ROM as the whole alt ROM image (the start is inside its BEEPER), the
    printer buffer (the game's variables) put back after NEXLOAD."""
    name = "Dynamite Dan II plain conversion, Sinclair's ROM as the alt ROM"
    stub_extra = b''
    setup_call = None
    hook_page_data = b''
    uses_printer_buffer = True
    keep_printer_buffer = True
    tail_addr = None
    sites = []

    def __init__(self):
        self.regblock = ROM_ORG
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        self.page = _rom_page(b'')
        self.extra_banks = {12: self.page + bytes(8192)}

    def apply(self, snap):
        pass


class DanPatch:
    name = 'Dynamite Dan II: Dan -> overlay hardware sprites (alt ROM hooks, hook page 21 at slot 0)'
    uses_printer_buffer = True
    keep_printer_buffer = True          # the game's variables live at 0x5B00-0x5BFF (NEXLOAD overwrites them)
    tail_addr = None                    # below the stack: 0x5C7A-0x5DD4 is never touched in the recording

    def __init__(self, prof=None, rom_code=None, page_data=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.hook_page_data = page_data if page_data is not None else tables() + bytes(8192 - 1024)
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        self.page = _rom_page(self.rom_code)
        self.sites = [(a, bytes.fromhex(s[0]), b'\xC3' + self.syms[s[1]].to_bytes(2, 'little')) for a, s in SITES.items()]
        self.extra_banks = {}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Dynamite Dan II patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %d (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.banks[0] = bytes(ram[32768:49152])
        self.extra_banks = {12: self.page + bytes(8192)}


# ---------------------------------------------------------------------------------------------
# Next-side state: NextRegs (speed, sprites, MMU slot 0), ports, the hook page, real time
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self, page=None, fast=8.0):
        self.nr = {7: 0, 0x50: 0xFF}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(16384)
        self.patp = 0
        self.aidx = self.abyte = 0
        self.sel = 0
        self.ports = []
        self.page = bytearray(page if page is not None else tables() + bytes(8192 - 1024))
        self.fast = fast
        self.R = None
        self.real = 0.0
        self.t_last = 0
        self.uploads_shown = 0

    def _mult(self):
        s = self.nr[7] & 3
        return self.fast if s == 3 else (1.0, 2.0, 4.0)[s]

    def start(self, regs):
        self.R, self.real, self.t_last = regs, 0.0, regs[25]

    def now(self):
        return self.real + (self.R[25] - self.t_last) / self._mult()

    def nextreg(self, reg, v):
        if reg == 7:
            self.real, self.t_last = self.now(), self.R[25]
        elif reg == 0x34:
            self.aidx = v & 127
        elif 0x35 <= reg <= 0x39:
            self.attr[self.aidx][reg - 0x35] = v
            if reg == 0x38 and not v & 0x40:
                self.attr[self.aidx][4] = 0
        self.nr[reg] = v

    def read_port(self, regs, port):
        if port == 0x253B:
            if self.sel == 7:
                s = self.nr[7] & 3
                return s << 4 | s
            return self.nr.get(self.sel, 0)
        return 0xFF

    def write_port(self, regs, port, v, *x):
        if port == 0x243B:
            self.sel = v
        elif port == 0x253B:
            self.nextreg(self.sel, v)
        elif port == 0x303B:
            self.patp = (v & 63) << 8 | (128 if v & 128 else 0)
            self.aidx, self.abyte = v & 127, 0
        elif port & 255 == 0x5B:
            if (self.patp >> 8) in self.shown_slots():
                self.uploads_shown += 1
            self.pat[self.patp] = v
            self.patp = (self.patp + 1) & 0x3FFF
        elif port & 255 == 0x57:
            n = self.aidx
            self.attr[n][self.abyte] = v
            self.abyte += 1
            if self.abyte == 4 and not self.attr[n][3] & 0x40:
                self.attr[n][4] = 0
                self.abyte = 5
            if self.abyte == 5:
                self.aidx, self.abyte = (n + 1) & 127, 0
        else:
            self.ports.append((port, v))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80)

    def shown_slots(self):
        return {a[3] & 63 for a in self.attr if a[3] & 0x80}

    def pixels(self, ids):
        """Opaque pixels of the visible sprites in ids, in ULA coordinates, inside the default clip window."""
        out = set()
        for i in ids:
            a0, a1, a2, a3, a4 = self.attr[i]
            if not a3 & 0x80:
                continue
            if not (a3 & 0x40 and a4 & 0x80):
                out.add(('not a 4-bit sprite', i))
                continue
            x = a0 + (a2 & 1) * 256 - 32
            y = a1 + (a4 & 1) * 256 - 32
            base = (a3 & 63) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                for k in range(8):
                    b = self.pat[base + j * 8 + k]
                    for px, on in ((x + 2 * k, b >> 4), (x + 2 * k + 1, b & 15)):
                        if on and 0 <= px < 256 and 0 <= y + j < 192:
                            out.add((px, y + j))
            if a2 & 0xF0 or a2 & 0x0E:
                out.add(('palette offset or mirror', i))
        return out


# ---------------------------------------------------------------------------------------------
# One event: original and patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov (ROM writes dropped)."""

    def __init__(self, get, zero=()):
        self.get, self.zero, self.ov = get, zero, {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        for lo, hi in self.zero:
            if lo <= a < hi:
                return 0
        return self.get(a)

    def __setitem__(self, a, v):
        if a >= 0x4000:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: alt ROM image 1, the hook page at 0x0000 while NR 0x50 = 21, site bytes patched."""

    def __init__(self, get, alt, psite, ns):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.ns, self.romw = alt, psite, ns, 0

    def __getitem__(self, a):
        if a < 0x4000:
            if a < 0x2000 and self.ns.nr.get(0x50, 0xFF) == HPAGE:
                return self.ns.page[a]
            return self.alt[a]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < 0x4000:
            if a < 0x2000 and self.ns.nr.get(0x50, 0xFF) == HPAGE:
                self.ns.page[a] = v
            else:
                self.romw += 1
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ports):
        self.ports = ports

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, v, *x):
        self.ports.append((port, v))


def _run(sim, stop, limit=500000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _alt(patch):
    from .nextboot import alt_image
    return alt_image(patch)


def _rw():
    from .dizzy6 import _rw_simulator
    return _rw_simulator()


def _stop_for(pc, get, R):
    resume = SITES[pc][2]
    if resume is not None:
        return lambda r: r[24] == resume
    sp0 = R[12]
    ret = get(sp0) | get(sp0 + 1) << 8
    return lambda r: r[24] == ret and r[12] == (sp0 + 2) & 0xFFFF


def canvas_ink(get, R, alt):
    """Dan's visible ink pixels of the plot at 31796: the ORIGINAL plot run to 31883 on a blank screen and a blank
    background buffer (attributes kept: they decide which cells he is drawn in) -> {(x, y)}."""
    from .simpool import machine
    o = _Ov(get, (SCREEN, GFX_BG))
    s = machine(_rw(), o, list(R), 'c')
    s.set_tracer(_Ports([]))
    if not _run(s, lambda r: r[24] == 31883):
        return None
    out = set()
    for a, v in o.ov.items():
        if SCREEN[0] <= a < SCREEN[1] and v:
            x, y = (a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38)
            for k in range(8):
                if v & (0x80 >> k):
                    out.add((x + k, y))
    return out


def event(patch, pc, get, R, ns, alt, psite):
    """-> (failures, original T, patched real T in 3.5 MHz T)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop = _stop_for(pc, get, R)
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports))
    if not _run(so, stop):
        return ['original did not reach the resume point'], 0, 0
    p = _OvP(get, alt, psite, ns)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(ns)
    ns.start(sp.registers)
    speed = ns.nr[7]
    n0 = len(ns.ports)
    try:
        reached = _run(sp, stop)
    except Exception as x:                     # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]], 0, 0
    if not reached:
        return ['hook did not reach the resume point'], 0, 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr[7] != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr[7]))
    if ns.nr.get(0x50, 0xFF) != 0xFF:
        fl.append('hook page left mapped at 0x0000')
    if ports != ns.ports[n0:]:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[n0:][:3]))
    del ns.ports[n0:]
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        if top - 64 <= a < top:                 # dead stack below the live SP (the hooks' own pushes)
            continue
        vo, vp = o[a], p[a]
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    return fl, so.registers[25] - R[25], ns.now()


def verify(patch, rzx_path, stop=None, progress=None, collect=0, speed=0, fast=8.0):
    """Replay the RZX (the original); at every site an event (original vs patched from the same state); Dan's sprites
    against the original plot's ink on a blank canvas; old and new covered from the plot's entry to its exit; every
    hide; at every main loop head the shown sprites = the last plot's ink. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    SITE = {a for a, old, new in patch.sites}
    INTER = set(INTERIORS)
    states = collections.defaultdict(list)
    cnt = collections.Counter()

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.ns = NextState(patch.hook_page_data, fast)
            h.ns.nr[7] = speed
            h.ink = None                # the last plot's ink (what the shown sprites must be), None = hidden
            h.layer = {}                # screen address -> the byte Dan's last plot wrote (to see other writers)
            h.dirty = False

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress and n % 5000 == 0:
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
                h.fail('game wrote a patch site', (a, pc))
            if a in h.layer and not 31796 <= pc < 32091 and v != h.layer[a]:
                del h.layer[a]
                c['other writes over Dan\'s pixels while shown, pc %d' % pc] += 1

        def before(h, pc):
            if pc in SITE:
                kind = SITES[pc][3]
                c[kind] += 1
                cnt[pc] += 1
                if h.R[26]:
                    h.fail('interrupts on at a hook site', (pc,))
                if collect and len(states[kind]) < collect and c[kind] % 37 == 1:
                    states[kind].append((list(h.R), bytes(h.get(a) for a in range(65536))))
                ns = h.ns
                cur0 = ns.page[CUR]
                before_attr = [list(a) for a in ns.attr]
                truth = canvas_ink(h.get, h.R, alt) if pc == 31796 else None
                if pc == 31796 and truth is None:
                    h.fail('canvas run did not reach 31883')
                old = ns.pixels(range(8))
                fl, t_o, t_p = event(patch, pc, h.get, h.R, ns, alt, psite)
                for k in fl:
                    h.fail('%s: %s' % (kind, k))
                c['T original, %s' % kind] += t_o
                c['T patched (real, 3.5 MHz T at x%.1f), %s' % (ns.fast, kind)] += int(t_p)
                if ns.uploads_shown:
                    h.fail('pattern upload into a shown sprite', (kind, ns.uploads_shown))
                    ns.uploads_shown = 0
                if pc == 31796:
                    s = ns.page[CUR]
                    if s == cur0:
                        h.fail('plot did not switch sets')
                    new = ns.pixels(range(4 * s, 4 * s + 4))
                    if truth is not None and new != truth:
                        h.fail('new sprites differ from the original plot', (len(new - truth), len(truth - new)))
                    if any(ns.attr[i] != before_attr[i] for i in range(8) if i // 4 != s):
                        h.fail('plot changed the old set')
                    if not old <= ns.pixels(range(8)):
                        h.fail('old image not kept to the plot\'s exit')
                    c['plot pixels'] += len(new)
                    h.ink = new
                elif pc == 31883:
                    s = ns.page[CUR]
                    if any(ns.visible(i) for i in range(4 * (s ^ 1), 4 * (s ^ 1) + 4)):
                        h.fail('old set still shown after the plot')
                    if h.ink is not None and ns.pixels(range(8)) != h.ink:
                        h.fail('shown sprites differ from the plot after the ring')
                    h.dirty = True
                    h.layer = {}
                    if h.ink:
                        for (x, y) in h.ink:
                            a = 0x4000 | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)
                            h.layer[a] = h.get(a)
                else:
                    if any(ns.visible(i) for i in range(8)):
                        h.fail('sprite left shown after a %s hide' % kind)
                    h.ink = None
                    h.layer = {}
                    h.dirty = True
            elif pc in INTER:
                cnt[pc] += 1
            elif pc == LOOP and h.dirty:
                h.dirty = False
                c['loop checks'] += 1
                got = h.ns.pixels(range(8))
                want = h.ink or set()
                if got != want:
                    h.fail('shown sprites differ from Dan\'s last plot at a loop head', (len(got ^ want),))
                else:
                    c['sprite pixels compared at loop heads'] += len(got)
                if any(h.ns.visible(i) for i in range(8, 128)):
                    h.fail('a sprite past 7 shown')

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    for a in INTER:
        if cnt[a]:
            c['jump into a patched instruction (%d)!' % a] += 1
    if collect:
        return c, dict(ex), dict(states)
    return c, dict(ex)


# ---------------------------------------------------------------------------------------------
# Unit cases (paths and edges the recording does not reach) and the negative controls
# ---------------------------------------------------------------------------------------------

KINDS = (0x00, 0x45, 0x46, 0x05, 0x02, 0x30, 0x38, 0x80, 0xC0, 0x47, 0x10, 0x07)   # empty, 69, BRIGHT, inks, behind


def _plot_case(patch, R, mem, alt, psite, speed, shown=True):
    """One e_dan event from a captured state (mem: 64K bytes): the event's failures and the new set against the
    original plot's canvas ink."""
    ns = NextState(patch.hook_page_data)
    ns.nr[7] = speed
    ns.page[CUR] = 1                            # set 1 shown last: this plot shows set 0
    if shown:                                   # the other set on show: the plot must leave it
        for k in range(4, 8):
            ns.attr[k] = [9, 9, 0, 0xC0 | 2, 0x80]
    g = mem.__getitem__
    truth = canvas_ink(g, R, alt)
    fl, _, _ = event(patch, 31796, g, R, ns, alt, psite)
    bad = list(fl)
    if truth is None:
        bad.append('canvas run did not return')
    else:
        got = ns.pixels(range(4))
        if got != truth:
            bad.append('sprites %d pixels off the plot' % len(got ^ truth))
    if shown and any(ns.attr[k] != [9, 9, 0, 0xC0 | 2, 0x80] for k in range(4, 8)):
        bad.append('the old set changed')
    return bad


def unit_tests(patch, states, quick=False):
    """Plot cases: rows 255 (one cell above the screen) to 20, columns 0-29, clip rows 17 / 18 / 23, every attribute
    kind in every cell position, graphics full and the recorded ones, four CPU speeds; the ring and the three hides
    from recorded states with every sprite shown, four speeds (hooklib.hide_cases); the every-site clock matrix."""
    import random
    from . import hooklib
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    rnd = random.Random(2)
    plots = states.get('plot', [])[:2 if quick else 4]
    n = 0
    for R, mem in plots:
        de = R[4] << 8 | R[5]
        for row, col in ((255, 0), (0, 29), (7, 13), (14, 26), (15, 3), (16, 20), (17, 1), (20, 10)):
            for clip in ((17,) if quick else (17, 18, 23)):
                for fill in ('recorded', 'full'):
                    m = bytearray(mem)
                    m[CLIP] = clip
                    if fill == 'full':
                        m[de:de + 96] = bytes([0xFF]) * 96
                    for r in range(4):
                        for k in range(3):
                            rr = (row + r) & 255
                            if rr < 24:
                                m[0x5800 + rr * 32 + col + k] = KINDS[(n + r * 3 + k) % len(KINDS)]
                    R2 = list(R)
                    R2[6], R2[7] = row, col
                    n += 1
                    bad = _plot_case(patch, R2, m, alt, psite, n % 4)
                    key = 'plot hook'
                    c[key + (' FAIL!' if bad else ' ok')] += 1
                    if bad and c['  example'] < 3:
                        c['  example'] += 1
                        c['  plot row %d col %d clip %d %s: %s' % (row, col, clip, fill, bad[:2])] += 1
    for R, mem in states.get('ring', [])[:2 if quick else 4]:
        for speed in range(4):
            ns = NextState(patch.hook_page_data)
            ns.nr[7] = speed
            ns.page[CUR] = speed & 1
            for k in range(8):
                ns.attr[k] = [9, 9, 0, 0xC0 | (k // 4 * 2), 0x80]
            fl, _, _ = event(patch, 31883, bytes(mem).__getitem__, R, ns, alt, psite)
            old = (speed & 1) ^ 1
            bad = list(fl) + ['old sprite %d left shown' % k for k in range(4 * old, 4 * old + 4) if ns.visible(k)]
            bad += ['new sprite %d hidden' % k for k in range(4 * (old ^ 1), 4 * (old ^ 1) + 4) if not ns.visible(k)]
            c['ring hook' + (' FAIL!' if bad else ' ok')] += 1
            if bad and c['  example'] < 3:
                c['  example'] += 1
                c['  ring speed %d: %s' % (speed, bad[:2])] += 1
    hstates = [st for k in ('room', 'background', 'restart') for st in states.get(k, [])[:2]]

    def run_hide(pc, st, speed):
        R, mem = st
        ns = NextState(patch.hook_page_data)
        ns.nr[7] = speed
        for k in range(8):
            ns.attr[k] = [9, 9, 0, 0xC0 | (k // 4 * 2), 0x80]
        R2 = list(R)
        R2[24] = pc
        fl, _, _ = event(patch, pc, bytes(mem).__getitem__, R2, ns, alt, psite)
        return fl, [k for k in range(128) if ns.visible(k)]
    c.update(hooklib.hide_cases(hstates, HIDES, run_hide, speeds=4, per_site=2 if quick else 4))

    def run_site(site, clock):
        kind = SITES[site][3]
        st = (states.get(kind) or hstates)[0]
        R, mem = st
        R2 = list(R)
        R2[24] = site
        ns = NextState(patch.hook_page_data)
        ns.nr[7] = clock
        fl, _, _ = event(patch, site, bytes(mem).__getitem__, R2, ns, alt, psite)
        return ns.nr[7], (tuple(fl), tuple(map(tuple, ns.attr[:8])), bytes(ns.pat[:1024]), bytes(ns.page[CUR:CUR + 1]))
    m, rows = hooklib.every_site(sorted(SITES), run_site)
    c.update({'every-site ' + k: v for k, v in m.items()})
    return c


def _broken(patch, sym, new, at=0):
    import copy
    q = copy.copy(patch)
    a = patch.syms[sym] - ROM_ORG + at
    code = bytearray(patch.rom_code)
    code[a:a + len(new)] = new
    q.rom_code = bytes(code)
    q.page = _rom_page(q.rom_code)
    q.extra_banks = dict(patch.extra_banks)
    return q


def _rset_at(patch, sym):
    """Offset from sym of the RSET's ADD A,n operand (push bc / ld b,a / add a,n)."""
    a = patch.syms[sym] - ROM_ORG
    i = patch.rom_code.index(b'\xC5\x47\xC6', a)
    return i + 3 - a


def negative_patches(patch):
    import copy
    no_site = copy.copy(patch)
    no_site.sites = [s for s in patch.sites if s[0] != 31883]
    r_at = _rset_at(patch, 'e_room')
    r_val = patch.rom_code[patch.syms['e_room'] - ROM_ORG + r_at]
    return [('hidden cells shown', _broken(patch, 'neg_vis', b'\0\0')),
            ('sprites one line low', _broken(patch, 'neg_y', b'\x01\x21\x00')),
            ('hook page left at 0x0000', _broken(patch, 'neg_page', b'\0\0\0\0')),
            ('old set never hidden', _broken(patch, 'neg_old', b'\0\0\0\0')),
            ('ring leaves the CPU at 28 MHz', _broken(patch, 'neg_spd', b'\0\0\0')),
            ('room set-up leaves the sprites', _broken(patch, 'neg_room', b'\0\0\0')),
            ('background put back leaves the sprites', _broken(patch, 'neg_bg', b'\0\0\0')),
            ('game over leaves the sprites', _broken(patch, 'neg_rst', b'\0\0\0')),
            ('R one off after a room set-up', _broken(patch, 'e_room', bytes([(r_val + 1) & 0x7F]), r_at)),
            ('plot exit site not applied', no_site)]


# ---------------------------------------------------------------------------------------------
# Builds and the whole run
# ---------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    res = []
    for label, fn, patch in (('Plain', name + '.nex', PlainPatch()), ('Sprites', name + '_sprites.nex', DanPatch())):
        path = os.path.join(out, fn)
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch)
        tail = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, patch if patch.sites else patch, tail)
        bad2 = check(path, z80, patch, tail, nexload=True)
        say('%-10s: %s  %s  boot %s, with NEXLOAD %s; tail 0x%04X-0x%04X' % (
            label, fn, md5(path), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200],
            'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200], tail[0], tail[1] - 1))
        res.append(not bad and not bad2)
        if label == 'Sprites':
            sprite_patch = patch
    return all(res), sprite_patch


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : dynamite_dan_2 (Dan as overlay sprites over the original plot; enemies keep their own colours)')
    ok, patch = build(z80, out, name, say)
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['plot'] or not c['loop checks']:
            fails['no plot reached: nothing verified'] = 1
        say('Verify    : %s  %d frames, %d plots (%d sprite pixels), %d rings, %d room set-ups, %d backgrounds put '
            'back, %d game overs, %d loop-head checks (%d pixels) -> %s' % (
                os.path.basename(r), c['frames'], c['plot'], c['plot pixels'], c['ring'], c['room'], c['background'],
                c['restart'], c['loop checks'], c['sprite pixels compared at loop heads'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        t_o = sum(v for k, v in c.items() if k.startswith('T original'))
        t_p = sum(v for k, v in c.items() if k.startswith('T patched'))
        say('Hook time : the five sites %d T in the original, %d T real in the build (x8 at 28 MHz): %+d T, '
            '%+.3f%% of the %d frames' % (t_o, t_p, t_p - t_o, 100.0 * (t_p - t_o) / max(1, c['frames'] * 69888),
                                          c['frames']))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
        u = unit_tests(patch, states, quick=bool(quick))
        ufail = {k: v for k, v in u.items() if k.endswith('FAIL!')}
        fails.update(ufail)
        missed = []
        for nm, q in negative_patches(patch):
            vc = verify(q, r, stop=min(quick or 1500, 1500))[0]
            caught = any(k.endswith('!') for k in vc) or any(k.endswith('FAIL!') for k in unit_tests(q, states, quick=True))
            if not caught:
                missed.append(nm)
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught%s' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')),
            len(negative_patches(patch)) - len(missed), len(negative_patches(patch)),
            (' (missed: %s)' % ', '.join(missed)) if missed else ''))
        for k in sorted(u):
            if k.startswith('  ') and k.strip() != 'example':
                say('            %s' % k.strip())
        ok = ok and not fails
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


# ---------------------------------------------------------------------------------------------
# The .nxc: the player's TOSEC TZX, the build's start state, the loading picture, the menu's cheats
# ---------------------------------------------------------------------------------------------

TZX = 'Dynamite Dan II - Dr. Blitzen and the Islands of Arcanum (1986)(Mirrorsoft).tzx'
TZX_MD5 = 'c9485e5da096085181c8a7b77e6c0d39'
START = RECORD + '.z80'                 # the recording's start state (the title), from the TZX but for 1,070 bytes
SCREEN_OFFSET = 652                     # the SCREEN$ in the TZX (6,915-byte block: flag, a pad byte, the screen)
CHEATS = RECORD + '_nxc.pok'            # the menu's 8 cheats, original bytes as guards (games/dynamite_dan_2.md)


def make_nxc(ref_dir, build_dir, out, proof=None, info=None, patch_by=None):
    """OUT.nxc from the auto build: TAP1 from the TZX with the start state, the loading picture from the player's own
    file while patching, the cheats as trainers; the .nxc must rebuild the sprite build byte for byte, and each trainer
    must write exactly its POKEs. -> (path, the tool's lines)."""
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    tzx = os.path.join(ref_dir, TZX)
    if hashlib.md5(open(tzx, 'rb').read()).hexdigest() != TZX_MD5:
        raise ValueError('%s is not the TOSEC release (MD5 %s)' % (tzx, TZX_MD5))
    base = os.path.join(build_dir, RECORD + '_sprites.nex')
    game = open(tzx, 'rb').read()
    tmp = out + '.0'
    argv = ['make', base, tzx, '--start', os.path.join(ref_dir, START), '-o', tmp, '--file', TZX,
            '--title', 'Dynamite Dan II', '--publisher', 'Mirrorsoft, 1986', '--patch-version', '1.0', '--rom', '2']
    if patch_by:
        argv += ['--patch-by', patch_by]
    for k, v in (proof or {}).items():
        argv += ['--proof', '%s=%s' % (k, v)]
    lines = nxcout._run(nxc, argv)
    f = open(tmp, 'rb').read()
    os.remove(tmp)
    f = nxc.set_field(f, game, 'build_screen', str(SCREEN_OFFSET))
    for k, v in (info or {}).items():
        f = nxc.set_field(f, game, k, v)
    skipped = []
    f = nxc.import_pok(f, game, open(os.path.join(ref_dir, CHEATS)).read(), publisher='Mirrorsoft, 1986', skipped=skipped)
    if skipped:
        raise ValueError('cheats refused: %s' % skipped)
    want = open(base, 'rb').read()
    if nxc.apply(f, game=game) != want:
        raise ValueError('the .nxc does not rebuild the sprite build')
    for name, pokes in nxc.parse_pok(open(os.path.join(ref_dir, CHEATS)).read()):
        got = nxc.apply(f, game=game, chosen=[nxc.sentence_case(name)])
        diff = [i for i in range(len(want)) if got[i] != want[i]]
        if len(diff) != len(pokes):
            raise ValueError('trainer %s changes %d bytes, its POKEs %d' % (name, len(diff), len(pokes)))
    open(out, 'wb').write(f)
    return out, lines


if __name__ == '__main__':
    import sys
    if len(sys.argv) >= 5 and sys.argv[1] == 'nxc':
        fields = json.load(open(sys.argv[5])) if len(sys.argv) > 5 else {}
        path, lines = make_nxc(sys.argv[2], sys.argv[3], sys.argv[4], fields.get('proof'), fields.get('info'),
                               fields.get('patch_by'))
        print('\n'.join(l for l in lines if l.strip())[-2500:])
        print('wrote %s; rebuilds the sprite build exactly; every trainer writes only its POKEs' % path)
    else:
        print('python -m nexclash.dynamite_dan_2 nxc REFERENCE_DIR BUILD_DIR OUT.nxc [FIELDS.json]')
