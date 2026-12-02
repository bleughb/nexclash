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

1.1 Enhanced colours (a menu line, off by default; the default stays 1.0 byte for byte): the same hooks assembled with
ENHANCED (asm/dynamite_dan_2_enhanced.asm, the same entry points) paint Dan from the owner's approved painting
(docs/profiles/dynamite_dan_2_enhanced_colours.json; nexclash/dynamite_dan_2_paint.py): the plot's window is looked up
among the composer's 12 states and each drawn byte takes its pens from the pose's plane (banks 13, 14).
"""
import collections
import hashlib
import itertools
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


def _profile_path(enhanced=False):
    return os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + ('_enhanced' if enhanced else '') + '.json')


def load_profile(enhanced=False):
    return json.load(open(_profile_path(enhanced)))


ENHANCED_COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '_enhanced_colours.json')
SETUP_MAX = 96                          # bank 10 bytes 0x1000+: the longer setup (Enhanced: 90 bytes), zero-padded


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

    def __init__(self, prof=None, rom_code=None, page_data=None, paint=None, read=None, states=None):
        """paint: a colour map (non-empty: the Enhanced colours, read(a) = the game's memory the composer runs on)."""
        self.paint = {k: v for k, v in (paint or {}).items() if k != 'palette'}
        self.prof = prof or load_profile(bool(self.paint))
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.palette = [0, CYAN] + [0] * 14
        self.pages, self.enhanced = {}, None
        if self.paint:
            from .dynamite_dan_2_paint import Enhanced
            self.enhanced = enh = Enhanced(read, self.paint, states)
            self.palette = enh.palette
            self.pages = enh.pages()
            self.stub_extra = enh.setup(self.stub_extra, self.syms['pal'] - self.setup_call)
            if page_data is None:
                page_data = enh.page_data(tables())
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
        self.extra_banks = self.private_banks()

    def private_banks(self):
        """The banks the game never reads: 12 (the alt ROM image), and with Enhanced 13-14 (the pen planes)."""
        out = {12: self.page + bytes(8192)}
        if self.enhanced:
            out.update(self.enhanced.banks())
        return out


# ---------------------------------------------------------------------------------------------
# Next-side state: NextRegs (speed, sprites, MMU slot 0), ports, the hook page, real time
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self, page=None, fast=8.0, pages=None):
        self.nr = {7: 0, 0x50: 0xFF, 0x57: 1}
        self.pages = pages or {}        # Enhanced: the pen-plane pages the hook maps at 0xE000 (MMU slot 7)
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

    def pens(self, ids):
        """{(x, y): 4-bit pen} of the opaque pixels of the visible sprites in ids (as pixels())."""
        out = {}
        for i in ids:
            a0, a1, a2, a3, a4 = self.attr[i]
            if not (a3 & 0x80 and a3 & 0x40 and a4 & 0x80):
                continue
            x = a0 + (a2 & 1) * 256 - 32
            y = a1 + (a4 & 1) * 256 - 32
            base = (a3 & 63) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                for k in range(8):
                    b = self.pat[base + j * 8 + k]
                    for px, on in ((x + 2 * k, b >> 4), (x + 2 * k + 1, b & 15)):
                        if on and 0 <= px < 256 and 0 <= y + j < 192:
                            out[px, y + j] = on
        return out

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
    """The patched machine: alt ROM image 1, the hook page at 0x0000 while NR 0x50 = 21, a pen-plane page at 0xE000
    while NR 0x57 is not the game's page 1 (Enhanced), site bytes patched."""

    def __init__(self, get, alt, psite, ns):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.ns, self.romw, self.planew = alt, psite, ns, 0, 0

    def __getitem__(self, a):
        if a >= 0xE000 and self.ns.nr.get(0x57, 1) != 1:
            pg = self.ns.pages.get(self.ns.nr[0x57])
            return pg[a - 0xE000] if pg else 0xFF
        if a < 0x4000:
            if a < 0x2000 and self.ns.nr.get(0x50, 0xFF) == HPAGE:
                return self.ns.page[a]
            return self.alt[a]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a >= 0xE000 and self.ns.nr.get(0x57, 1) != 1:
            self.planew += 1
        elif a < 0x4000:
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


def painted(patch, get, R, truth):
    """Enhanced: the painting's colour of each visible ink pixel of the plot at 31796 (state R) -> {(x, y): 8-bit colour,
    None where painted transparent}."""
    from .dynamite_dan_2_paint import expected
    de = R[4] << 8 | R[5]
    row = R[6] if R[6] < 128 else R[6] - 256
    return expected(patch.paint, bytes(get((de + i) & 0xFFFF) for i in range(96)), 8 * R[7], 8 * row, truth)


def colour_faults(patch, ns, ids, want):
    """Sprites ids against painted(): -> (shape faults, colour faults, pixels compared)."""
    pens = ns.pens(ids)
    shape = set(pens) ^ {p for p, c in want.items() if c is not None}
    wrong = sum(1 for p, c in want.items() if c is not None and p in pens and patch.palette[pens[p]] != c)
    return len(shape), wrong, len(pens)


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
    if p.planew:
        fl.append('hook wrote %d bytes while a pen-plane page was at 0xE000' % p.planew)
    if ns.nr.get(0x57, 1) != 1:
        fl.append('MMU slot 7 left at page %d' % ns.nr[0x57])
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
            h.ns = NextState(patch.hook_page_data, fast, getattr(patch, 'pages', None))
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
                    if truth is not None and patch.paint:
                        want = painted(patch, h.get, h.R, truth)
                        nshape, nwrong, ncmp = colour_faults(patch, ns, range(4 * s, 4 * s + 4), want)
                        if nshape:
                            h.fail('new sprites differ from the original plot less its transparent paint', (nshape,))
                        if nwrong:
                            h.fail('sprite colours differ from the painting', (nwrong,))
                        c['painted pixels compared'] += ncmp
                        truth = {p for p, v in want.items() if v is not None}
                    elif truth is not None and new != truth:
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
    ns = NextState(patch.hook_page_data, pages=getattr(patch, 'pages', None))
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
    elif patch.paint:
        nshape, nwrong, _ = colour_faults(patch, ns, range(4), painted(patch, g, R, truth))
        if nshape or nwrong:
            bad.append('sprites %d pixels off the plot, %d off the painting' % (nshape, nwrong))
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
            ns = NextState(patch.hook_page_data, pages=getattr(patch, 'pages', None))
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
        ns = NextState(patch.hook_page_data, pages=getattr(patch, 'pages', None))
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
        ns = NextState(patch.hook_page_data, pages=getattr(patch, 'pages', None))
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
            ('plot exit site not applied', no_site)] + (enhanced_negatives(patch) if patch.paint else [])


def enhanced_negatives(patch):
    """Broken Enhanced builds, each with its own tables: blank pen planes, blank window sums (every plot takes 1.0's
    cyan), the window's row offset left out of the plane address, MMU slot 7 left on the plane page."""
    import copy
    blank = copy.copy(patch)
    blank.pages = {p: bytes(8192) for p in patch.pages}
    sums = copy.copy(patch)
    d = bytearray(patch.hook_page_data)
    d[0x0800:0x0C80] = bytes(0x480)
    sums.hook_page_data = bytes(d)
    at = patch.rom_code.index(bytes.fromhex('dd7c8787ed31'), patch.syms['ex_pat'] - ROM_ORG) + 4
    return [('Enhanced: blank pen planes', blank), ('Enhanced: blank window sums', sums),
            ('Enhanced: row offset left out', _broken(patch, 'ex_pat', b'\0\0', at - (patch.syms['ex_pat'] - ROM_ORG))),
            ('Enhanced: MMU slot 7 left on the plane page', _broken(patch, 'neg_mmu', b'\0\0\0'))]


def setup_palette(patch):
    """The sprite palette the setup writes (NR 0x41 from index NR 0x40), run in the simulator -> 16 values."""
    from .simpool import machine
    from .z80n import install
    mem = bytearray(65536)
    mem[0xD000:0xD000 + len(patch.stub_extra)] = patch.stub_extra
    mem[0x5D00:0x5D02] = b'\0\0'
    pal, idx = [0] * 16, [0]

    def nr(reg, v):
        if reg == 0x40:
            idx[0] = v
        elif reg == 0x41:
            if idx[0] < 16:
                pal[idx[0]] = v
            idx[0] += 1
    s = machine(_rw(), mem, None, 'setup')
    install(s, nr)
    s.set_tracer(_Ports([]))
    R = s.registers
    R[24], R[12] = 0xD000, 0x5D00
    _run(s, lambda r: r[24] == 0, 5000)
    return pal


def enhanced_unit_tests(patch, states, quick=False, ref_dir=None):
    """Every pose: each of the composer's states in each copy and row offset, drawn from a recorded plot state, against
    the original plot and the painting; windows no state has (a changed byte, off the buffer, past the last offset) take
    1.0's cyan; the setup's palette; the identity of the start snapshot; the approved painting (in ref_dir, the staged
    inputs beside the recording) read back = the Enhanced map. -> Counter, failures end in '!'."""
    from . import dynamite_dan_2_paint as dp
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    st = patch.enhanced.states
    for R, mem in states.get('plot', [])[:1]:
        for si, c_, k in itertools.product(range(len(st)), range(dp.COPIES), dp.OFFSETS):
            if quick and (si + c_ + k) % 7:
                continue
            m = bytearray(mem)
            m[dp.BUF:dp.BUF + len(st[si])] = st[si]
            R2 = list(R)
            de = dp.BUF + dp.COPY * c_ + k
            R2[4], R2[5] = de >> 8, de & 255
            bad = _plot_case(patch, R2, m, alt, psite, (si + k) % 4)
            c['Enhanced pose' + (' FAIL!' if bad else ' ok')] += 1
            if bad and c['  example'] < 3:
                c['  example'] += 1
                c['  pose state %d copy %d offset %d: %s' % (si, c_, k, bad[:2])] += 1
        for label, de, poke in (('a changed byte', dp.BUF + 4, 1), ('off the buffer', 0x7000, 0),
                                ('past the copy\'s last offset', dp.BUF + 10, 0)):
            m = bytearray(mem)
            m[dp.BUF:dp.BUF + len(st[0])] = st[0]
            if poke:
                m[de + 40] ^= 0x10
            R2 = list(R)
            R2[4], R2[5] = de >> 8, de & 255
            bad = _plot_case(patch, R2, m, alt, psite, 3)
            c['Enhanced unknown window (%s)%s' % (label, ' FAIL!' if bad else ' ok')] += 1
    pal = setup_palette(patch)
    c['Enhanced setup palette' + (' ok' if pal == patch.palette else ' FAIL!')] += 1
    want = dict(schema=1, game=RECORD, engine=RECORD, keys=dp.KEYS, inputs={'snapshot_md5': dp.START_MD5}, geometry=None)
    snap = getattr(patch, 'snapshot_read', None)
    if snap:
        c['Enhanced identity' + (' ok' if dp.identity(snap) == want else ' FAIL!')] += 1
    ref = os.path.join(ref_dir or '', PAINTING)
    if ref_dir and os.path.exists(ref):
        c['Enhanced painting read back = the map' + (' ok' if read_painting(ref) == enhanced_colours() else ' FAIL!')] += 1
    return c


PAINTING = 'Dynamite_Dan_II_PAINTING_SPRITES_painted.png'
HOLES = ((375, 101),)       # D32's hole, painted on the owner's sheet: kept see-through as he asked (2026-11-30)


def read_painting(png, layout=None):
    """The approved painting read back as the Enhanced map: coloursheet.read (clear), the HOLES kept see-through."""
    from . import coloursheet as cs, recolour as rc
    lay = layout or rc.find_layout(png)
    m, _ = cs.read(png, lay, clear=True)
    for comp in cs.load_layout(lay)['composites']:
        part = comp['parts'][0]
        v = part['pixels']
        for i in range(0, len(v), 6):
            if (comp['x'] + v[i], comp['y'] + v[i + 1]) in HOLES and not v[i + 4]:
                key = part['keys'][v[i + 2]]
                cs.set_state(m, key, v[i + 3], 'D', part['entries'][key])
    return m


# ---------------------------------------------------------------------------------------------
# Enhanced colours and recolour (docs/COLOURS.md RECOLOUR). The build default map is empty (1.0); the Enhanced set's map
# is dynamite_dan_2_enhanced_colours.json (the owner's approved painting, 2026-11-30). recolour rewrites only banks the
# game never reads: 10 (the setup's palette, the hook page), 12 (the alt ROM image), 13-14 (the pen planes).
# ---------------------------------------------------------------------------------------------

RECOLOUR = {'game': RECORD, 'output': 'sprites', 'colours': 'docs/profiles/dynamite_dan_2_colours.json', 'clear': True,
            'note': "Dynamite Dan II: Dan's keys are his composed pose (D + sha256 of the trimmed picture), row, byte; "
                    "bit 0 the leftmost pixel; indexes into the first game's sheet palette (nexclash/dynamite_dan_2_paint.py).",
            'default_hint': "(the Enhanced set's map is docs/profiles/dynamite_dan_2_enhanced_colours.json: copy the "
                            "_colours.json there, then rebuild + verify; the default build stays 1.0)"}


def enhanced_colours(build=False):
    """The Enhanced set's map; build: as the build loads it ($NEXCLASH_COLOURS, the selftest guard's empty map)."""
    from . import coloursheet, recolour
    return coloursheet.load(recolour.build_colours_path(ENHANCED_COLOURS) if build else ENHANCED_COLOURS)


def load_colours(path=None):
    from . import coloursheet, recolour
    p = recolour.build_colours_path(path or os.path.join(_HERE, '..', RECOLOUR['colours']))
    return coloursheet.load(p) if os.path.isfile(p) else {}


def colour_identity(peek):
    from .dynamite_dan_2_paint import identity
    return identity(peek)


def _rebank(nex, new):
    """.nex bytes with banks replaced, added or removed (None) -> .nex bytes as z80tonex.write_nex lays them out."""
    from . import recolour as rc, z80tonex as zt
    from .nextboot import nex_screen_size
    have = rc.banks(nex)
    for b, v in new.items():
        if v is None:
            have.pop(b, None)
        else:
            have[b] = bytes(v)
    head = bytearray(nex[:512])
    for b in range(112):
        head[18 + b] = 1 if b in have else 0
    head[9] = len(have)
    return bytes(head) + bytes(nex[512:512 + nex_screen_size(nex[10])]) + b''.join(
        have[b] for b in zt.BANK_FILE_ORDER if b in have)


def _stub_words(patch):
    """The stub's three words that follow the alt ROM hook length: LD DE (the register block's copy at 0xE000),
    LD BC (the fill length), LD SP (the register block)."""
    rb = patch.regblock
    return [(0x11, 0xE000 + rb - 0x2000), (0x01, rb + 20 - ROM_ORG), (0x31, rb)]


def recolour(nex, cmap):
    """The build with colour map cmap: empty -> the 1.0 sprites, else the Enhanced colours. Refuses a .nex that is not
    a Dynamite Dan II sprite build (banks, hook sites, the hook code of either set)."""
    from . import recolour as rc
    bk = rc.banks(nex)
    if any(b not in bk for b in (0, 2, 5, 10, 12)):
        raise ValueError('not a Dynamite Dan II sprite build (banks %s)' % sorted(bk))
    peek = rc.nex_peek(nex)
    plain = DanPatch()
    for a, old, new in plain.sites:
        if bytes(peek(a + i) for i in range(len(new))) != new:
            raise ValueError('not a Dynamite Dan II build: hook site %d' % a)
    if bk[12][:8192] not in (plain.page, _rom_page(bytes.fromhex(load_profile(True)['hooks']['rom']))):
        raise ValueError('not a Dynamite Dan II build: hook code of neither colour set')
    paint = {k: v for k, v in (cmap or {}).items() if k != 'palette'}
    patch = DanPatch(paint=paint, read=peek) if paint else plain
    src = plain if bk[12][:8192] == plain.page else DanPatch(prof=load_profile(True))
    b10 = bytearray(bk[10])
    for (op, was), (_, now) in zip(_stub_words(src), _stub_words(patch)):     # the stub's alt ROM fill and start
        at = [i for i in range(0x1000 - 2) if b10[i] == op and b10[i + 1] | b10[i + 2] << 8 == was]
        if len(at) != 1:
            raise ValueError('not a Dynamite Dan II build: the stub has %d copies of %02X %04X' % (len(at), op, was))
        b10[at[0] + 1:at[0] + 3] = bytes((now & 255, now >> 8))
    if len(patch.stub_extra) > SETUP_MAX:
        raise ValueError('setup longer than %d bytes' % SETUP_MAX)
    b10[0x1000:0x1000 + SETUP_MAX] = patch.stub_extra.ljust(SETUP_MAX, b'\0')
    b10[0x2000:0x4000] = patch.hook_page_data
    new = {10: bytes(b10), 13: None, 14: None}
    new.update(patch.private_banks())
    out = _rebank(nex, new)
    nb = rc.banks(out)
    return out, {'banks changed': sorted(b for b in set(nb) | set(bk) if nb.get(b) != bk.get(b)),
                 'colour set': 'Enhanced' if paint else '1.0 (no paint)', 'map entries': len(paint)}


def default_map_for_nex(nex):
    """The map a build holds: the Enhanced map when the build is the Enhanced set, else empty."""
    try:
        m = enhanced_colours()
        if recolour(nex, m)[0] == nex:
            return m
    except (ValueError, OSError):
        pass
    return {}


def _snapshot_read(z80):
    from skoolkit.snapshot import get_snapshot
    mem = get_snapshot(z80)
    return lambda a: mem[a]


def enhanced_patch(z80, cmap=None):
    """The Enhanced set's patch for the snapshot z80 (cmap: default the approved painting's map)."""
    rd = _snapshot_read(z80)
    p = DanPatch(paint=cmap if cmap is not None else enhanced_colours(build=True), read=rd)
    p.snapshot_read = rd
    return p


# ---------------------------------------------------------------------------------------------
# Builds and the whole run
# ---------------------------------------------------------------------------------------------

def build(z80, out, name, say=print, enhanced=True):
    """Plain, 1.0 sprites and (enhanced) the Enhanced set; boot checks; recolour turns 1.0 and Enhanced into each
    other byte for byte. -> (ok, 1.0 patch, Enhanced patch or None)."""
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    res = []
    jobs = [('Plain', name + '.nex', PlainPatch()), ('Sprites', name + '_sprites.nex', DanPatch())]
    enh = None
    if enhanced:
        enh = enhanced_patch(z80)
        jobs.append(('Enhanced', name + '_enhanced.nex', enh))
    for label, fn, patch in jobs:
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
    if enh and not enh.paint:
        say('Recolour  : no Enhanced map: the Enhanced build is the 1.0 build')
    elif enh:
        spr = open(os.path.join(out, name + '_sprites.nex'), 'rb').read()
        enx = open(os.path.join(out, name + '_enhanced.nex'), 'rb').read()
        up, down = recolour(spr, enh.paint)[0], recolour(enx, {})[0]
        say('Recolour  : 1.0 with the painting = the Enhanced build %s; the Enhanced build with no map = 1.0 %s; '
            '%d map entries, %d composed states, pens %s' % (
                'yes' if up == enx else 'NO', 'yes' if down == spr else 'NO', len(enh.paint), len(enh.enhanced.states),
                ' '.join('%02X' % v for v in enh.palette[1:len(enh.enhanced.pen)])))
        res.append(up == enx and down == spr)
    return all(res), sprite_patch, enh


def _mode_patch(mode, z80):
    return enhanced_patch(z80) if mode == 'Enhanced' else DanPatch()


def _verify_job(job):
    """One colour set on one recording: the replay, its unit cases and its negative controls -> (lines, failures)."""
    mode, z80, r, quick = job
    patch = _mode_patch(mode, z80)
    out, fails = [], {}
    c, ex, states = verify(patch, r, stop=quick, collect=6)
    fails.update({k: v for k, v in c.items() if k.endswith('!')})
    if not c['plot'] or not c['loop checks']:
        fails['no plot reached: nothing verified'] = 1
    out.append('Verify    : %s %s  %d frames, %d plots (%d sprite pixels%s), %d rings, %d room set-ups, %d backgrounds '
               'put back, %d game overs, %d loop-head checks (%d pixels) -> %s' % (
                   mode, os.path.basename(r), c['frames'], c['plot'], c['plot pixels'],
                   ', %d against the painting' % c['painted pixels compared'] if patch.paint else '', c['ring'],
                   c['room'], c['background'], c['restart'], c['loop checks'], c['sprite pixels compared at loop heads'],
                   'IDENTICAL' if not fails else 'FAILED %s' % fails))
    t_o = sum(v for k, v in c.items() if k.startswith('T original'))
    t_p = sum(v for k, v in c.items() if k.startswith('T patched'))
    out.append('Hook time : %s: the five sites %d T in the original, %d T real in the build (x8 at 28 MHz): %+d T, '
               '%+.3f%% of the %d frames' % (mode, t_o, t_p, t_p - t_o, 100.0 * (t_p - t_o) / max(1, c['frames'] * 69888),
                                             c['frames']))
    for k, v in ex.items():
        out.append('            %s: %s' % (k, str(v)[:220]))
    u = unit_tests(patch, states, quick=bool(quick))
    if patch.paint:
        u.update(enhanced_unit_tests(patch, states, quick=bool(quick), ref_dir=os.path.dirname(os.path.abspath(r))))
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    missed = []
    negs = negative_patches(patch)
    for nm, q in negs:
        vc = verify(q, r, stop=min(quick or 1500, 1500))[0]
        caught = any(k.endswith('!') for k in vc) or any(k.endswith('FAIL!') for k in unit_tests(q, states, quick=True))
        if not caught:
            missed.append(nm)
    if patch.paint:                         # the setup's palette (the verifier maps pens through patch.palette)
        import copy
        q = copy.copy(patch)
        q.stub_extra = DanPatch().stub_extra
        negs = negs + [('Enhanced: 1.0 setup palette', q)]
        if setup_palette(q) == patch.palette:
            missed.append('Enhanced: 1.0 setup palette')
    if missed:
        fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
    out.append('Unit      : %s: %s; negative controls: %d of %d caught%s' % (
        mode, ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')),
        len(negs) - len(missed), len(negs), (' (missed: %s)' % ', '.join(missed)) if missed else ''))
    for k in sorted(u):
        if k.startswith('  ') and k.strip() != 'example':
            out.append('            %s' % k.strip())
    return out, fails


def auto(a, z80, name, out, say):
    """Plain, 1.0 sprites and the Enhanced set (boot checks, recolour both ways), then each recording verified with
    both colour sets, their unit cases and negative controls (two processes)."""
    from concurrent.futures import ProcessPoolExecutor
    say('Game      : %s' % name)
    say('Engine    : dynamite_dan_2 (Dan as overlay sprites over the original plot; enemies keep their own colours; '
        'Enhanced colours: Dan from the owner\'s painting)')
    ok, patch, enh = build(z80, out, name, say)
    quick = getattr(a, 'quick', None)
    jobs = [(mode, z80, r, quick) for r in list(a.rzx or []) for mode in ('1.0', 'Enhanced')]
    if len(jobs) > 1 and int(os.environ.get('NEXCLASH_WORKERS', 2)) > 1:
        with ProcessPoolExecutor(max_workers=min(len(jobs), int(os.environ.get('NEXCLASH_WORKERS', 2)))) as ex:
            results = list(ex.map(_verify_job, jobs))
    else:
        results = [_verify_job(j) for j in jobs]
    for lines, fails in results:
        for line in lines:
            say(line)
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


def _nxc_tool(tool=None):
    """The nxc tool: the published nxc repo's tools/nxc.py when given (its path), else the toolkit's copy."""
    if not tool:
        from . import nxc, nxcout
        nxc.ZX0_DIR = nxcout.zx0_dir()
        return nxc
    import importlib.util
    from . import nxcout
    os.environ.setdefault('NXC_ZX0_DIR', nxcout.zx0_dir())
    spec = importlib.util.spec_from_file_location('nxc_published', tool)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.ZX0_DIR = os.environ['NXC_ZX0_DIR']
    return mod


def make_nxc(ref_dir, build_dir, out, proof=None, info=None, patch_by=None, version='1.0', enhanced=False, tool=None):
    """OUT.nxc from the auto build: TAP1 from the TZX with the start state, the loading picture from the player's own
    file while patching, the cheats as trainers, and (enhanced) the Enhanced set as the colours line, off by default.
    The .nxc must rebuild the sprite build (and the Enhanced build) byte for byte, and each trainer must write exactly
    its POKEs in each. tool: the nxc tool to make it with (the published tools/nxc.py). -> (path, the tool's lines)."""
    from . import nxcout
    nxc = _nxc_tool(tool)
    tzx = os.path.join(ref_dir, TZX)
    if hashlib.md5(open(tzx, 'rb').read()).hexdigest() != TZX_MD5:
        raise ValueError('%s is not the TOSEC release (MD5 %s)' % (tzx, TZX_MD5))
    base = os.path.join(build_dir, RECORD + '_sprites.nex')
    enx = os.path.join(build_dir, RECORD + '_enhanced.nex')
    game = open(tzx, 'rb').read()
    tmp = out + '.0'
    argv = ['make', base, tzx, '--start', os.path.join(ref_dir, START), '-o', tmp, '--file', TZX,
            '--title', 'Dynamite Dan II', '--publisher', 'Mirrorsoft, 1986', '--patch-version', version, '--rom', '2']
    if enhanced:
        argv += ['--colours', 'Enhanced=%s' % enx]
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
    sets = [(None, open(base, 'rb').read())] + ([('Enhanced', open(enx, 'rb').read())] if enhanced else [])
    for cs, want in sets:
        if nxc.apply(f, game=game, colours=cs) != want:
            raise ValueError('the .nxc does not rebuild the %s build' % (cs or 'sprite'))
        for name, pokes in nxc.parse_pok(open(os.path.join(ref_dir, CHEATS)).read()):
            got = nxc.apply(f, game=game, colours=cs, chosen=[nxc.sentence_case(name)])
            diff = [i for i in range(len(want)) if got[i] != want[i]]
            if len(diff) != len(pokes):
                raise ValueError('trainer %s changes %d bytes, its POKEs %d (%s)' % (name, len(diff), len(pokes), cs))
    open(out, 'wb').write(f)
    return out, lines


if __name__ == '__main__':
    import sys
    if len(sys.argv) >= 5 and sys.argv[1] == 'nxc':
        fields = json.load(open(sys.argv[5])) if len(sys.argv) > 5 else {}
        path, lines = make_nxc(sys.argv[2], sys.argv[3], sys.argv[4], fields.get('proof'), fields.get('info'),
                               fields.get('patch_by'), fields.get('version', '1.0'), fields.get('enhanced', False),
                               fields.get('tool'))
        print('\n'.join(l for l in lines if l.strip())[-2500:])
        print('wrote %s; rebuilds the sprite build%s exactly; every trainer writes only its POKEs' % (
            path, ' and the Enhanced build' if fields.get('enhanced') else ''))
    else:
        print('python -m nexclash.dynamite_dan_2 nxc REFERENCE_DIR BUILD_DIR OUT.nxc [FIELDS.json]')
