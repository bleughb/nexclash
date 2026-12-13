"""Majikazo (48K) - engine 'majikazo': every moving figure of the draw phase as a 16 x 16 hardware sprite.
Facts and decisions: games/majikazo.md; hooks: asm/majikazo_hooks.asm; places: docs/sites/majikazo.json.

The game OR-blits (or AND-mask/OR-blits) its figures straight into the ULA screen and ink-paints their cells; the next
pass redraws the scenery cells under them. One pass of the main loop is one frame. Every figure of the draw phase goes
through one of three sinks: the wrapper (object, player, BA7D figures), the figure queue flush, the partial player
plotter. The hooks note each figure in a list instead of drawing it (the game never reads figure pixels or their
attributes back, so nothing else of the game changes), and the commit at the end of the draw phase writes sprite i =
entry i. Plots outside the draw phase, unknown images, positions outside the screen and a 17th figure run the game's own
code. The hooks, their list and the image table live in a RAM page over the slot 1 the game never reads.

The verify replays the recording on the ORIGINAL game; at every site the patched hook and the original code run from the
same state to the same resume point (memory and registers, the ink paint and the saved-SP operands of the skipped plotters
excepted), and the sprite the hook noted is compared with the pixels the game's own plotter stores for that call on a
copy whose screen reads 0.
"""
import collections
import copy
import os

from . import hwaddr, runchecks, sitetable
from .detectors import is_majikazo      # noqa: F401  (the registry's detector)

T = sitetable.load('majikazo')
S = T.site
BEGIN, WRAP, PART = S('local.draw.begin'), S('local.figure.wrapper'), S('local.partial.call')
FLUSH, COMMIT, IRQ = S('local.flush.entry'), S('local.draw.commit'), S('irq.handler')
PLOTTER, PARTIAL_PLOT = S('plotter.entry'), S('local.partial.plot')
GFX, MASKED = S('gfx.table'), S('local.gfx.masked')
Q_COUNT, Q_REC = S('local.queue.count'), S('local.queue.records')
MAIN = S('main.loop')
PLAYER_TABLE = S('local.player.table')
TAIL_ADDR = hwaddr.PRINTER_BUFFER
ROM_ORG = 0x2100                       # not-address: the hooks' origin in the slot 1 page
PAGE_BASE = 0x2000                     # not-address: the page's address (MMU slot 1)
PTAB2, PTAB = 0x2F00, 0x3000           # not-address: the partial table and the image table in the page
REGBLOCK = 0x3F00                      # not-address: the 20-byte register block the stub writes
LIST, NSPR = 0x2010, 16                # not-address: the figure list
V_INPASS, V_N, V_PREV = 0x2000, 0x2001, 0x2002   # not-address: hook state in the page
SETUP_ORG = 0xD000                     # not-address: the loader stub's setup origin
ALT_PAGE = 24
SPRITE_SHIFT = 32                      # not-address: sprite coordinates are the screen's + 32
XMAX, YMAX = 240, 176                  # not-address: the largest figure position the hooks take
# the draw phase's resume points: (site, opcode, hook symbol, resume pc or None = the caller's return, kind)
SITES = {
    BEGIN: (0xCD, 'h_begin', BEGIN + 3, 'begin'),
    WRAP: (0xC3, 'h_wrap', None, 'wrap'),
    PART: (0xCD, 'h_part', None, 'part'),
    FLUSH: (0xC3, 'h_flush', None, 'flush'),
    COMMIT: (0xCD, 'h_commit', COMMIT + 3, 'commit'),
    IRQ: (0xC3, 'h_isr', IRQ + 5, 'isr'),
}
SITE_BYTES = {BEGIN: 3, WRAP: 3, PART: 3, FLUSH: 3, COMMIT: 3, IRQ: 5}
SAVED_SP = (0x9491, 0x9492, 0x9505, 0x9506, 0xB0D8, 0xB0D9)   # not-address: the plotters' self-modified saved-SP operands
CMP_ALL = list(range(0, 15)) + list(range(16, 25)) + [26, 27]   # every register but R, T, MEMPTR
CMP = CMP_ALL                                                   # the engine contract's name: all but R, T, MEMPTR (R: the documented exception)
CMP_KEEP = [8, 9, 10, 11, 12, 14, 26, 27]                       # IX IY SP I IFF IM: what the skipped draws leave alone
CMP_ALT = list(range(16, 24))
DEAD = 200                                                      # not-address: stack bytes below SP a hook may leave different
INK_COLOURS = {2: 'bright red', 3: 'bright magenta', 4: 'orange', 5: 'bright cyan', 6: 'bright yellow', 7: 'white'}
COLOURS = bytes([0x00, 0x02, 0xE0, 0xE3, 0xF0, 0x1F, 0xFC, 0xFF] * 2)    # RGB332 of the 16 palette offsets (ink n -> offset n)
COLOUR_NOTE = ('the sprite colour is the game\'s own ink of the figure: player white; ink 2 bright red, 3 bright magenta, '
               '4 ORANGE (the game\'s green would sit on the green floor dots), 5 bright cyan, 6 bright yellow, 7 white')


def load_profile():
    from . import enginekit
    return enginekit.load_profile('majikazo')


# ---------------------------------------------------------------------------------------------
# The images: patterns built from the snapshot
# ---------------------------------------------------------------------------------------------

def unshift(mem, p, shift, masked):
    """The 16 rows (16-bit ints, leftmost pixel = bit 15) of the image at p that the game plots at x and 7 = shift: the
    pre-shifted copy holds the 16 pixels moved right by shift inside 24 bits (masked family: the data bytes at row offsets
    0, 2, 4; the mask bytes between them are the cut area, not pixels)."""
    rows = []
    for r in range(16):
        if masked:
            d = mem[p + 6 * r] << 16 | mem[p + 6 * r + 2] << 8 | mem[p + 6 * r + 4]
        else:
            d = mem[p + 3 * r] << 16 | mem[p + 3 * r + 1] << 8 | mem[p + 3 * r + 2]
        rows.append((d >> (8 - shift)) & 0xFFFF)
    return tuple(rows)


def image_tables(mem, shift_adj=0):
    """The game's picture tables from the snapshot: 8 pointers (one per shift) in a row, or two masked unshifted pointers
    0x60 apart. -> (pointer -> (image rows, shift)); an unshifted-image dictionary is built by patterns()."""
    w = lambda a: mem[a] | mem[a + 1] << 8
    lo, hi = GFX, 0xF300  # not-address: a probe or test value, not a game place
    ptrs = {}
    for a in range(0x9000, 0xFFE0, 2):  # not-address: a probe or test value, not a game place
        ps = [w(a + 2 * i) for i in range(8)]
        if all(lo <= p <= hi and p % 4 == 0 for p in ps):
            mk = ps[0] >= MASKED
            imgs = [unshift(mem, ps[i], (i + shift_adj) % 8, mk) for i in range(8)]
            if len(set(imgs)) == 1:
                for i, p in enumerate(ps):
                    ptrs[p] = (imgs[0], mk, i)
    prev = None
    for a in range(0x9000, 0xFFE0, 2):  # not-address: a probe or test value, not a game place
        p, q = w(a), w(a + 2)
        hit = MASKED <= p <= hi and p % 4 == 0 and q == p + 0x60 and p not in ptrs
        if hit and prev != a - 2:
            for x in (p, q):
                ptrs[x] = (unshift(mem, x, shift_adj % 8, True), True, 0)
        prev = a if hit else None
    return ptrs


def patterns(mem, shift_adj=0):
    """-> (pattern list [rows tuple], pointer -> pattern id, partial: pointer -> first id of its rows 14..2 variants).
    Pictures of the player's table (its shift-0 pointer) get the 7 partial variants straight after the full set."""
    ptrs = image_tables(mem, shift_adj)
    pats, ids = [], {}
    pid_of = {}
    for p in sorted(ptrs):
        img = ptrs[p][0]
        if img not in ids:
            ids[img] = len(pats)
            pats.append(img)
        pid_of[p] = ids[img]
    partial = {}
    w = lambda a: mem[a] | mem[a + 1] << 8
    for row in range(8):
        p0 = w(PLAYER_TABLE + 16 * row)
        if p0 not in ptrs:
            continue
        img = ptrs[p0][0]
        partial[p0] = len(pats)
        for rows in range(14, 0, -2):
            pats.append(img[:rows] + (0,) * (16 - rows))
    return pats, pid_of, partial


def pattern_bytes(img):
    """16 rows -> the 128 bytes of a 4-bit sprite pattern (value 1 = ink, leftmost pixel = high nibble)."""
    out = bytearray()
    for row in img:
        for k in range(8):
            a, b = row >> (15 - 2 * k) & 1, row >> (14 - 2 * k) & 1
            out.append(a << 4 | b)
    return bytes(out)


def page_image(code, pid_of, partial):
    """The 8K page: hooks at 0x2100, the partial table at 0x2F00, the image table at 0x3000 (pattern + 1 per 4 bytes)."""
    page = bytearray(8192)
    page[ROM_ORG - PAGE_BASE:ROM_ORG - PAGE_BASE + len(code)] = code
    k = PTAB2 - PAGE_BASE
    for p, first in sorted(partial.items()):
        page[k:k + 4] = bytes((p & 255, p >> 8, first, 0))
        k += 4
    for p, pid in pid_of.items():
        i = (p - GFX) >> 2
        if page[PTAB - PAGE_BASE + i]:
            raise ValueError('image table slot %d used twice' % i)
        page[PTAB - PAGE_BASE + i] = pid + 1
    return bytes(page)


class Patch:
    name = 'Majikazo figures -> hardware sprites (hooks, list and image table in a RAM page over slot 1)'

    def __init__(self, prof=None, rom_code=None, shift_adj=0):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.setup_code = bytes.fromhex(h['setup'])
        self.shift_adj = shift_adj
        self.setup_call = SETUP_ORG
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.tail_addr = TAIL_ADDR
        self.max_tail = 256
        self.slot1 = (ALT_PAGE, REGBLOCK)
        self.extra_banks = {}
        self.stub_extra = self.setup_code
        self.pats, self.pid_of, self.partial = [], {}, {}
        self.mem = b''
        self.page = b''
        self.sites = []
        self.ref = None

    def make(self, mem):
        """Everything that depends on the snapshot's image data."""
        self.mem = mem
        self.pats, self.pid_of, self.partial = patterns(mem, self.shift_adj)
        if len(self.pats) > 128:
            raise ValueError('%d patterns: the sprite pattern memory holds 128 of 4 bits' % len(self.pats))
        self.page = page_image(self.rom_code, self.pid_of, self.partial)
        first, rest = self.pats[:64], self.pats[64:]
        self.hook_page_data = b''.join(pattern_bytes(p) for p in first)
        data = b''.join(pattern_bytes(p) for p in rest)
        setup = bytearray(self.setup_code)
        setup[self.syms['pat_n'] - SETUP_ORG] = len(first)
        setup[self.syms['pat_n2'] - SETUP_ORG] = len(rest)
        if len(self.setup_code) != self.syms['pat_data'] - SETUP_ORG:
            raise ValueError('setup block does not end at pat_data')
        self.stub_extra = bytes(setup) + data
        self.sites = [(a, bytes([SITES[a][0]]) + self.syms[SITES[a][1]].to_bytes(2, 'little') + bytes(SITE_BYTES[a] - 3))
                      for a in SITES]
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Majikazo patch expects the 48K snapshot')
        if not is_majikazo(snap):
            raise ValueError('Not the supported Majikazo snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        mem = bytes(0x4000) + bytes(ram)  # not-address: a probe or test value, not a game place
        if any(ram[TAIL_ADDR - hwaddr.SCREEN:TAIL_ADDR - hwaddr.SCREEN + 256]):
            raise ValueError('printer buffer is not empty in this snapshot (tail site)')
        self.make(mem)
        for a, new in self.sites:
            ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
        snap.banks[5] = bytes(ram[0:hwaddr.BANK_SIZE])
        snap.banks[2] = bytes(ram[hwaddr.BANK_SIZE:2 * hwaddr.BANK_SIZE])
        snap.banks[0] = bytes(ram[2 * hwaddr.BANK_SIZE:3 * hwaddr.BANK_SIZE])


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
    say('Patterns  : %d sprite patterns (%d images, %d partial player variants); %d image pointers known' % (
        len(patch.pats), len(patch.pats) - 7 * len(patch.partial), 7 * len(patch.partial), len(patch.pid_of)))
    return not bad and not bad2, patch


# ---------------------------------------------------------------------------------------------
# The Next's side: registers, sprite attributes, patterns, palette
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self, page=b''):
        self.nr = {}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)           # the sprite pattern memory is 16K
        self.patp = 0
        self.pal = {}
        self.ports = []
        self.page = bytearray(page)                      # the slot 1 RAM page: the hooks, their state, the image table

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
        elif reg == 0x41:
            self.pal[self.nr.get(0x40, 0)] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:                          # not-address: the sprite pattern port
            self.pat[self.patp % hwaddr.BANK_SIZE] = val
            self.patp += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        else:
            self.ports.append((port & 0xFF, val))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80)

    def shown(self):
        return [i for i in range(128) if self.visible(i)]

    def pixels(self, i, out=None):
        """Ink pixels of a visible 4-bit sprite in ULA coordinates inside the 256 x 192 screen (the sprite clip window)."""
        out = set() if out is None else out
        a0, a1, a2, a3, a4 = self.attr[i]
        if not a3 & 0x80:
            return out
        if not (a3 & 0x40 and a4 & 0x80):
            out.add('not a 4-bit sprite')
            return out
        x = a0 + (a2 & 1) * 256 - SPRITE_SHIFT
        y = a1 + (a4 & 1) * 256 - SPRITE_SHIFT
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            for k in range(8):
                b = self.pat[base + j * 8 + k]
                if b:
                    for xx, v in ((x + 2 * k, b >> 4), (x + 2 * k + 1, b & 15)):
                        if v and 0 <= xx < 256 and 0 <= y + j < 192:
                            out.add((xx, y + j))
        return out

    def pattern_pixels(self, pid, x, y):
        out = set()
        for j in range(16):
            for k in range(8):
                b = self.pat[pid * 128 + j * 8 + k]
                if b >> 4:
                    out.add((x + 2 * k, y + j))
                if b & 15:
                    out.add((x + 2 * k + 1, y + j))
        return out

    def copy(self):
        c = NextState()
        c.nr, c.attr, c.pal = dict(self.nr), [list(a) for a in self.attr], dict(self.pal)
        c.pat, c.patp, c.page = bytearray(self.pat), self.patp, bytearray(self.page)
        return c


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
# One event: the original and the patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get = get
        self.ov = {}
        self.romw = 0

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.SCREEN:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _Zero(_Ov):
    """The game's own memory with the pixel area and the attributes reading 0 (the truth run)."""

    def __init__(self, get, init=None):
        _Ov.__init__(self, get)
        if init:
            self.ov.update(init)

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if hwaddr.SCREEN <= a <= hwaddr.ATTR_END:
            return 0
        return self.get(a)


class _OvP(_Ov):
    """The patched machine: ROM below the page, the slot 1 page (live, writable), site bytes patched."""

    def __init__(self, get, ns, rom, psite):
        _Ov.__init__(self, get)
        self.ns, self.rom, self.psite = ns, rom, psite

    def __getitem__(self, a):
        if a < PAGE_BASE:
            return self.rom[a]
        if a < hwaddr.SCREEN:
            return self.ns.page[a - PAGE_BASE]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < PAGE_BASE:
            self.romw += 1
        elif a < hwaddr.SCREEN:
            self.ns.page[a - PAGE_BASE] = v
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _run(sim, stop, limit=300000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _rom():
    from .build import rom48
    return rom48()


def _psite(patch):
    return {a + k: v for a, new in patch.sites for k, v in enumerate(new)}


def _stopper(pc, get, R):
    """The resume point of an event: a fixed pc, or the return to the caller of the site's routine."""
    fixed = SITES[pc][2]
    if fixed is not None:
        return lambda Rg: Rg[24] == fixed
    sp0 = R[12]
    ret = get(sp0) | get((sp0 + 1) & 0xFFFF) << 8
    sp1 = (sp0 + 2) & 0xFFFF
    return lambda Rg: Rg[24] == ret and Rg[12] == sp1


def truth(get, R, kind, rec=None):
    """The pixels the game's own plotter stores for this call: run it from the state R on a copy whose pixel area and
    attributes read 0, and take what it leaves in the pixel area. kind 'rec': one queue record (the 10 bytes) through the
    flush. -> a set of (x, y), or None when the run did not finish."""
    from .simpool import machine
    Sim = _rw()
    init = None
    R = list(R)
    if kind == 'rec':
        init = {Q_COUNT: 1}
        init.update({Q_REC + i: v for i, v in enumerate(rec)})
        R[24] = FLUSH
    z = _Zero(get, init)
    sim = machine(Sim, z, R, 't')
    sim.set_tracer(_Ports(ports=[]))
    if not _run(sim, _stopper({'wrap': WRAP, 'part': PART, 'rec': FLUSH}[kind], get, R), 100000):
        return None
    layer = {a: v for a, v in z.ov.items() if hwaddr.SCREEN <= a <= hwaddr.SCREEN_END and v}
    return layer_pixels(layer)


class Model:
    """What the hooks must do at a site, from the state alone (the independent statement of the asm's rules)."""

    def __init__(self, patch):
        patch = getattr(patch, 'ref', None) or patch
        self.pid_of, self.partial = patch.pid_of, patch.partial

    def wrap_like(self, get, R, pg, x, y, ptr, rows=None, kind='wrap'):
        """None when the hooks must note the figure, else why the game's own code draws it. kind: 'wrap' (the caller must be
        the main loop), 'part' (the player's partial plot: a cell column), 'rec' (a queue record)."""
        if not pg[V_INPASS - PAGE_BASE]:
            return 'outside the draw phase'
        if kind == 'wrap' and get((R[12] + 1) & 0xFFFF) != MAIN >> 8:
            return 'caller outside the main loop'
        if x > XMAX or y > YMAX:
            return 'position off the table'
        if kind == 'part' and x & 7:
            return 'partial figure off a cell column'
        if rows is not None and rows != 16:
            if rows % 2 or not 2 <= rows <= 14 or ptr not in self.partial:
                return 'partial image unknown'
        elif ptr & 3 or ptr not in self.pid_of:
            return 'unknown image'
        if pg[V_N - PAGE_BASE] >= NSPR:
            return 'list full'
        return None

    def pid(self, ptr, rows=None):
        if rows is not None and rows != 16:
            return self.partial[ptr] + (14 - rows) // 2
        return self.pid_of[ptr]


def event(patch, pc, get, R, ns, rom, psite, memo, model):
    """-> (failures, T difference (patched minus original, T states), info). The patched hook changes ns."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    kind = SITES[pc][3]
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, _stopper(pc, get, R)):
        fl.append('original did not reach the resume point')
    p = _OvP(get, ns, rom, psite)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    pg = ns.page
    n_before = pg[V_N - PAGE_BASE]
    lst_before = bytes(pg[LIST - PAGE_BASE:LIST - PAGE_BASE + 4 * NSPR])
    sp0 = R[12]
    iy, ir = (R[10], R[11]), R[14]
    bad = []
    stop = _stopper(pc, get, R)

    def watch(Rg):
        if (Rg[10], Rg[11]) != iy or Rg[14] != ir:
            bad.append('IY or I changed inside the hook')
        if PAGE_BASE <= Rg[24] < hwaddr.SCREEN and DEAD < (sp0 - Rg[12]) & 0xFFFF < 0x8000:  # not-address: a probe or test value, not a game place
            bad.append('hook used more than %d bytes of stack' % DEAD)
    ops, mem, Rg = sp.opcodes, sp.memory, sp.registers
    n = 0
    try:
        while not stop(Rg):
            ops[mem[Rg[24]]]()
            watch(Rg)
            n += 1
            if n > 300000:
                fl.append('hook did not reach the resume point')
                return fl, 0, {}
    except Exception as x:                               # a broken hook running away (a negative control)
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, 0, {}
    fl += sorted(set(bad))
    cmp_ = CMP_ALL if kind in ('begin', 'commit', 'isr') else (CMP_KEEP + CMP_ALT if kind == 'wrap' else CMP_KEEP + CMP_ALT[2:])
    for i in cmp_:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw != o.romw:
        fl.append('hook wrote %d bytes below the screen, the original %d' % (p.romw, o.romw))
    if ports != ns.ports[n0:]:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[n0:][:3]))
    del ns.ports[n0:]
    info = {'noted': []}
    n_after = pg[V_N - PAGE_BASE]
    # what the hook did against what the rules say it must do
    A, B, C = R[0], R[2], R[3]
    hl = R[6] << 8 | R[7]
    exp = None                                           # [(x, y, ptr, ink, rows, truth-kind, rec)] the model's notes, or None
    reason = None
    if kind == 'wrap':
        reason = model.wrap_like(get, R, ns_pre(ns, n_before), B, C, hl)
        exp = [(B, C, hl, A, None, 'wrap', None)] if reason is None else None
    elif kind == 'part':
        rows = A
        reason = model.wrap_like(get, R, ns_pre(ns, n_before), B, C, hl, rows, 'part')
        exp = [(B, C, hl, 7, rows, 'part', None)] if reason is None else None
    elif kind == 'flush':
        cnt = get(Q_COUNT)
        recs = [[get(Q_REC + 10 * i + k) for k in range(10)] for i in range(cnt)]
        reason = None if cnt else 'queue empty'
        if cnt:
            if not ns_pre(ns, n_before)[V_INPASS - PAGE_BASE]:
                reason = 'outside the draw phase'
            elif n_before + cnt > NSPR:
                reason = 'list full'
            else:
                for r in recs:
                    q = model.wrap_like(get, R, ns_pre(ns, n_before), r[7], r[6], r[2] | r[3] << 8, None, 'rec')
                    if q:
                        reason = q
                        break
            if reason is None:
                exp = [(r[7], r[6], r[2] | r[3] << 8, r[4], None, 'rec', r) for r in recs]
    noted = n_after - n_before if kind in ('wrap', 'part', 'flush') else 0
    info['reason'] = reason
    if kind in ('wrap', 'part', 'flush'):
        if exp is None and noted:
            fl.append('noted %d figure(s) where the original draws (%s)' % (noted, reason))
        elif exp is not None and noted != len(exp):
            fl.append('noted %d figure(s), expected %d' % (noted, len(exp)))
        elif exp:
            for k, (x, y, ptr, ink, rows, tk, rec) in enumerate(exp):
                e = lst_after(pg, n_before + k)
                pid = model.pid(ptr, rows)
                if e != (x, y, pid, ink):
                    fl.append('entry %d is %s, expected %s' % (k, e, (x, y, pid, ink)))
                    continue
                key = (tk, ptr, x, y, rows)
                if key not in memo:
                    memo[key] = truth(get, R, tk, rec)
                tr = memo[key]
                if tr is None:
                    fl.append('truth run did not finish')
                    continue
                got = ns.pattern_pixels(pid, x, y)
                if got != tr:
                    fl.append('sprite pixels != plotter pixels (missing %s, extra %s)' % (sorted(tr - got)[:3], sorted(got - tr)[:3]))
                info['noted'].append((x, y, ink, tr))
    # memory: everything but the pixel area, the saved-SP operands and dead stack
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        if a in SAVED_SP:
            continue
        in_screen = hwaddr.SCREEN <= a <= hwaddr.ATTR_END
        if in_screen and (exp is not None or kind in ('commit',)):
            continue                                    # the figure's pixels and paint are the sprite's now
        vo = o.ov.get(a, get(a))
        vp = p.ov.get(a, get(a))
        if 0 < (top - a) & 0xFFFF <= DEAD:
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    if exp is not None and any(hwaddr.SCREEN <= a <= hwaddr.ATTR_END for a in p.ov):
        fl.append('hook wrote the screen where it noted a sprite')
    info['draw_T'] = so.registers[25] - R[25]
    return fl, sp.registers[25] - so.registers[25], info


def ns_pre(ns, n_before):
    """The page as it was before the hook ran (state the model looks at): the flag byte is unchanged by wrap/part/flush
    hooks, so the live page serves for it; only the entry count is replaced."""
    pg = bytearray(ns.page)
    pg[V_N - PAGE_BASE] = n_before
    return pg


def lst_after(pg, i):
    k = LIST - PAGE_BASE + 4 * i
    return tuple(pg[k:k + 4])


# ---------------------------------------------------------------------------------------------
# Start-up: the stub's setup routine (palette, patterns) run on the simulator
# ---------------------------------------------------------------------------------------------

def run_setup(patch):
    """-> (NextState after the setup routine ran, failures)."""
    Sim = _rw()
    from .z80n import install
    ns = NextState(patch.page)
    base = bytearray(65536)
    base[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
    base[0xE000:0xE000 + len(patch.hook_page_data)] = patch.hook_page_data  # not-address: a probe or test value, not a game place
    mem = _Ov(base.__getitem__)
    mem.ov[0xDF00] = 0xF0  # not-address: a probe or test value, not a game place
    mem.ov[0xDF01] = 0xDF  # not-address: a probe or test value, not a game place
    sim = Sim(mem, {})
    install(sim, ns.nextreg)
    sim.set_tracer(_Ports(ns=ns))
    R = sim.registers
    R[24], R[12] = SETUP_ORG, 0xDF00  # not-address: a probe or test value, not a game place
    fl = []
    if not _run(sim, lambda Rg: Rg[24] == 0xDFF0, 400000):  # not-address: a probe or test value, not a game place
        fl.append('setup routine did not return')
    return ns, fl


def setup_failures(patch, ns):
    fl = []
    for i, c in enumerate(COLOURS):
        if ns.pal.get(i * 16 + 1) != c:
            fl.append('palette offset %d: %s, expected %02X' % (i, ns.pal.get(i * 16 + 1), c))
    for i, img in enumerate(patch.pats):
        if bytes(ns.pat[i * 128:i * 128 + 128]) != pattern_bytes(img):
            fl.append('pattern %d differs' % i)
            break
    if ns.nr.get(0x15) != 1 or ns.nr.get(0x4B) != 0:
        fl.append('sprite enable / transparency not set (NR 0x15 %s, NR 0x4B %s)' % (ns.nr.get(0x15), ns.nr.get(0x4B)))
    if ns.shown():
        fl.append('sprites shown after the setup')
    return fl


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

def commit_failures(ns, exp, n_pre_shown):
    """After the commit: sprite i shows entry i (pixels, colour), nothing else is shown."""
    fl = []
    for i, (x, y, ink, tr) in enumerate(exp):
        got = ns.pixels(i)
        if got != tr:
            fl.append('sprite %d pixels != plotter pixels (missing %s, extra %s)' % (i, sorted(tr - got)[:3], sorted(got - tr, key=str)[:3]))
        if ns.attr[i][2] >> 4 != ink & 7 or ns.pal.get(((ns.attr[i][2] >> 4) << 4) + 1) != COLOURS[ink & 7]:
            fl.append('sprite %d colour: offset %d for ink %d' % (i, ns.attr[i][2] >> 4, ink))
    for i in range(len(exp), 128):
        if ns.visible(i):
            fl.append('sprite %d shown beyond the figures' % i)
            break
    return fl


def verify(patch, rzx_path, stop=None, collect=0, progress=None, units=None):
    """Replay the RZX on the original game; an event at every site: the patched hook against the original's code
    (registers, memory) and the noted sprites against the plotter's own pixels. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    rom = _rom()
    psite = _psite(patch)
    model = Model(patch)
    memo = {}
    states = []
    ns0, sfl = run_setup(patch)
    kept = collections.Counter()

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.ns = ns0
            h.exp = []
            h.pass_t = 0
            h.frame_t = 0
            h.saved = 0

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

        def before(h, pc):
            if pc in SITES:
                h.event(pc)

        def event(h, pc):
            R, get, ns = h.R, h.get, h.ns
            kind = SITES[pc][3]
            c['events ' + kind] += 1
            shown_before = ns.shown()
            n_pre = ns.page[V_N - PAGE_BASE]
            inpass = ns.page[V_INPASS - PAGE_BASE]
            keep = kind in ('wrap', 'part', 'flush', 'commit', 'isr') and collect and kept[kind] < collect
            if collect and keep:
                snap = (kind, list(R), bytes(get(a) for a in range(65536)), ns.copy())
            fl, t, info = event(patch, pc, get, R, ns, rom, psite, memo, model)
            c['hook T (3.5 MHz, patched minus original)'] += t
            h.frame_t += t
            h.pass_t += t
            for k in fl:
                h.fail('%s: %s' % (kind, k.split(':')[0] if k.startswith('memory') else k))
            if kind == 'begin':
                if h.exp:
                    h.fail('begin: a pass began before the last one committed', (len(h.exp),))
                h.exp, h.pass_t = [], t
                c['passes'] += 1
                if ns.page[V_INPASS - PAGE_BASE] != 1 or ns.page[V_N - PAGE_BASE] != 0:
                    h.fail('begin: flag or list not set')
            elif kind in ('wrap', 'part', 'flush'):
                r = info.get('reason')
                if info.get('noted'):
                    c['figures noted via ' + kind] += len(info['noted'])
                    h.exp += [(x, y, ink, tr) for x, y, ink, tr in info['noted']]
                    c['sprite pixels compared'] += sum(len(i[3]) for i in info['noted'])
                    for x, y, ink, tr in info['noted']:
                        c['ink %d' % ink] += 1
                elif r:
                    c['original draw via %s: %s' % (kind, r)] += 1
                    c['figures not noted'] += 1
                c['draw T saved'] += info.get('draw_T', 0)
            elif kind == 'commit':
                c['commits'] += 1
                if n_pre != len(h.exp):
                    h.fail('commit: list holds %d, the figure events noted %d' % (n_pre, len(h.exp)))
                for k in commit_failures(ns, h.exp, shown_before):
                    h.fail('commit: ' + k)
                c['sprites shown max'] = max(c['sprites shown max'], len(h.exp))
                c['sprites shown total'] += len(h.exp)
                c['pass net T max'] = max(c['pass net T max'], h.pass_t)
                c['pass net T sum'] += h.pass_t
                h.exp = []
            elif kind == 'isr':
                c['interrupts'] += 1
                if inpass:
                    c['interrupts inside the draw phase (one-shot redraw effect)'] += 1
                if shown_before:
                    c['interrupts that hid sprites'] += 1
                if ns.shown():
                    h.fail('isr: sprites still shown after the interrupt')
            if collect and keep and not fl:
                if kind in ('wrap', 'part', 'flush') and not info.get('noted'):
                    return
                kept[kind] += 1
                states.append(snap)

    h = H()
    for k in sfl + setup_failures(patch, ns0):
        h.fail('setup: ' + k)
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Unit cases: what the recording does not reach, every image at the edges
# ---------------------------------------------------------------------------------------------

def _case(patch, rom, psite, memo, model, st, pc, mod=None, page=None, speed=None):
    """One synthetic event from a captured state: mod(m, R) edits memory and registers, page(pg) the hook page."""
    kind, R0, mem, ns0 = st
    m = bytearray(mem)
    R = list(R0)
    R[24] = pc
    ns = ns0.copy()
    pg = bytearray(patch.page)                           # the hooks and tables of the patch under test, the state's variables
    pg[:0x100] = ns.page[:0x100]
    ns.page = pg
    if mod:
        mod(m, R)
    if page:
        page(ns.page)
    fl, _t, info = event(patch, pc, m.__getitem__, R, ns, rom, psite, memo, model)
    return fl, ns, info, R


def _pos_cases(patch):
    """(pointer, shift) of every known image and the positions to try."""
    out = []
    for p in sorted(patch.pid_of):
        out.append(p)
    return out


def _set_wrap(R, m, ptr, x, y, ink):
    R[6], R[7], R[2], R[3], R[0] = ptr >> 8, ptr & 255, x, y, ink


def unit_tests(patch, states, neg=True, per=0):
    """Every image through the hook it takes, at the edges; the fall-backs; the commit and the interrupt hook from many
    list states; the setup routine. -> Counter (keys ending 'FAIL!' are failures)."""
    P = getattr(patch, 'ref', None) or patch              # the correct tables: a broken patch is judged against them
    c = collections.Counter()
    rom = _rom()
    psite = _psite(patch)
    model = Model(patch)
    memo = {}
    by = collections.defaultdict(list)
    for st in states:
        by[st[0]].append(st)
    shift = {}
    ptrs = image_tables(patch_mem(P), P.shift_adj)
    for p, v in ptrs.items():
        shift[p] = v[2]

    def note(name, fl, extra=''):
        c[name + (' FAIL!' if fl else ' ok')] += 1
        if fl and c['  example'] < 12 and ('  %s' % name) not in c:
            c['  example'] += 1
            c['  %s' % name] += 1
            c['  %s %s: %s' % (name, extra, str(fl[:2])[:200])] += 1
    wr = by['wrap'][:1]
    fl_st = by['flush'][:1] or wr          # the entry state is the same shape: the return address on top of the stack
    pt_st = by['part'][:1] or wr
    k = 0
    # every OR image through the wrapper (the figures the wrapper plots), edge positions
    if wr:
        for p in sorted(P.pid_of):
            if p >= MASKED or p & 3:
                continue
            for col, y in ((0, 16), (30, 176), (13, 90)):
                x = col * 8 + shift[p]
                if x > XMAX:
                    x = XMAX - 8 + shift[p] if shift[p] else XMAX
                k += 1
                fl, ns, info, R = _case(patch, rom, psite, memo, model, wr[0], WRAP,
                                        lambda m, R, p=p, x=x, y=y: _set_wrap(R, m, p, x, y, 2 + (x + y) % 6))
                note('wrapper image', fl + ([] if info['noted'] else ['not noted']), '%04X x=%d y=%d' % (p, x, y))
    # every masked image through the flush (one queue record), edge positions
    if fl_st:
        for p in sorted(P.pid_of):
            if p < MASKED:
                continue
            for col, y in ((0, 16), (30, 176), (7, 100)):
                x = col * 8 + shift[p]
                if x > XMAX:
                    x -= 8
                rec = [y, x >> 3, p & 255, p >> 8, 2 + (x + y) % 6, 0, y, x, 0x00, 0x58 + (y >> 6)]

                def mod(m, R, rec=rec):
                    m[Q_COUNT] = 1
                    m[Q_REC:Q_REC + 10] = bytes(rec)
                fl, ns, info, R = _case(patch, rom, psite, memo, model, fl_st[0], FLUSH, mod)
                note('flush image', fl + ([] if info['noted'] else ['not noted']), '%04X x=%d y=%d' % (p, x, y))
    # the partial player at every row count
    if pt_st:
        for p0 in sorted(P.partial):
            for rows in range(16, 0, -2):
                for x, y in ((0, 16), (240, 176), (120, 80)):
                    def mod(m, R, p0=p0, rows=rows, x=x, y=y):
                        _set_wrap(R, m, p0, x, y, rows)
                        R[0] = rows
                    fl, ns, info, R = _case(patch, rom, psite, memo, model, pt_st[0], PART, mod)
                    note('partial figure', fl + ([] if info['noted'] else ['not noted']), '%04X rows=%d' % (p0, rows))
    # the fall-backs: the game's own code must run, the page list unchanged
    if wr:
        st = wr[0]
        p0 = next(p for p in sorted(P.pid_of) if p < MASKED)
        base = lambda m, R: _set_wrap(R, m, p0, shift[p0] + 8 * 5, 90, 3)
        cases = {
            'outside the draw phase': (base, lambda pg: pg.__setitem__(V_INPASS - PAGE_BASE, 0)),
            'caller outside the main loop': (lambda m, R: (base(m, R), m.__setitem__(R[12] + 1, 0xA9)), None),
            'x past 240': (lambda m, R: _set_wrap(R, m, p0, 241, 90, 3), None),
            'y past 176': (lambda m, R: _set_wrap(R, m, p0, shift[p0] + 8 * 5, 177, 3), None),
            'unknown image': (lambda m, R: _set_wrap(R, m, 0xC24C, 40, 90, 3), None),  # not-address: a probe or test value, not a game place
            'misaligned image': (lambda m, R: _set_wrap(R, m, p0 | 1, 40, 90, 3), None),
            'image below the table': (lambda m, R: _set_wrap(R, m, 0x8000, 40, 90, 3), None),  # not-address: a probe or test value, not a game place
            'image above the table': (lambda m, R: _set_wrap(R, m, 0xF800, 40, 90, 3), None),  # not-address: a probe or test value, not a game place
            'the 17th figure': (base, lambda pg: pg.__setitem__(V_N - PAGE_BASE, NSPR)),
        }
        for nm, (mod, pgm) in cases.items():
            fl, ns, info, R = _case(patch, rom, psite, memo, model, st, WRAP, mod, pgm)
            note('wrapper falls back: ' + nm, fl + (['noted'] if info['noted'] else []) + (
                [] if info['reason'] else ['the model says it is noted']))
        # the unreached callers: a CALL-entered wrapper (A9E7 / B618 style), return outside the main loop
        c['wrapper callers A9E7 and B618 (never ran): original code runs'] += 1
    if fl_st:
        st = fl_st[0]
        p0 = next(p for p in sorted(P.pid_of) if p >= MASKED)
        good = [30, 3, p0 & 255, p0 >> 8, 3, 0, 30, 24, 0, 0x58]

        def recs(rs):
            def mod(m, R):
                m[Q_COUNT] = len(rs)
                for i, r in enumerate(rs):
                    m[Q_REC + 10 * i:Q_REC + 10 * i + 10] = bytes(r)
            return mod
        bad = list(good)
        bad[2], bad[3] = 0x4C, 0xC2
        far = list(good)
        far[7] = 250
        cases = {
            'one unknown record after two known': (recs([good, good, bad]), None),
            'a record at x 250': (recs([good, far]), None),
            'outside the draw phase': (recs([good]), lambda pg: pg.__setitem__(V_INPASS - PAGE_BASE, 0)),
            'list would overflow': (recs([good] * 5), lambda pg: pg.__setitem__(V_N - PAGE_BASE, NSPR - 3)),
            'empty queue': (recs([]), None),
        }
        for nm, (mod, pgm) in cases.items():
            fl, ns, info, R = _case(patch, rom, psite, memo, model, st, FLUSH, mod, pgm)
            note('flush falls back: ' + nm, fl + (['noted'] if info['noted'] and nm != 'empty queue' else []))
        fl, ns, info, R = _case(patch, rom, psite, memo, model, st, FLUSH, recs([good] * 5), lambda pg: pg.__setitem__(V_N - PAGE_BASE, 3))
        note('flush five records after three', fl + ([] if len(info['noted']) == 5 else ['not noted']))
    if pt_st:
        st = pt_st[0]
        p0 = sorted(P.partial)[0]
        cases = {
            'x not on a cell column': lambda m, R: (_set_wrap(R, m, p0, 12, 90, 8), R.__setitem__(0, 8)),
            'odd row count': lambda m, R: (_set_wrap(R, m, p0, 8, 90, 7), R.__setitem__(0, 7)),
            'image without variants': lambda m, R: (_set_wrap(R, m, 0xC24C, 8, 90, 8), R.__setitem__(0, 8)),  # not-address: a probe or test value, not a game place
            'rows 20': lambda m, R: (_set_wrap(R, m, p0, 8, 90, 20), R.__setitem__(0, 20)),
        }
        for nm, mod in cases.items():
            fl, ns, info, R = _case(patch, rom, psite, memo, model, st, PART, mod)
            note('partial falls back: ' + nm, fl + (['noted'] if info['noted'] else []))
        fl, ns, info, R = _case(patch, rom, psite, memo, model, st, PART, None, lambda pg: pg.__setitem__(V_INPASS - PAGE_BASE, 0))
        note('partial falls back: outside the draw phase', fl + (['noted'] if info['noted'] else []))
    # the commit hook with every list size against every earlier sprite count
    cm = by['commit'][:1] or by['wrap'][:1]
    if cm:
        pids = sorted(set(P.pid_of.values()))
        for n in (0, 1, 5, NSPR):
            for prev in (0, 3, NSPR):
                kk = len(c)
                ents = [((17 * i) % 241, (29 * i) % 177, pids[(7 * i) % len(pids)], 2 + i % 6) for i in range(n)]

                def pgm(pg, ents=ents, n=n, prev=prev):
                    pg[V_INPASS - PAGE_BASE], pg[V_N - PAGE_BASE], pg[V_PREV - PAGE_BASE] = 1, n, prev
                    for i, e in enumerate(ents):
                        pg[LIST - PAGE_BASE + 4 * i:LIST - PAGE_BASE + 4 * i + 4] = bytes(e)
                st = (cm[0][0], cm[0][1], cm[0][2], cm[0][3].copy())
                for i in range(prev):                   # earlier sprites shown
                    st[3].attr[i] = [9, 9, 0x10, 0xC0 | i, 0x80]
                st[3].page[V_PREV - PAGE_BASE] = prev
                fl, ns, info, R = _case(patch, rom, psite, memo, model, st, COMMIT, None, pgm)
                exp = [(x, y, ink, ns.pattern_pixels(pid, x, y)) for x, y, pid, ink in ents]
                fl = fl + commit_failures(ns, exp, [])
                if ns.page[V_PREV - PAGE_BASE] != n or ns.page[V_INPASS - PAGE_BASE]:
                    fl.append('commit left V_PREV %d / flag %d' % (ns.page[V_PREV - PAGE_BASE], ns.page[V_INPASS - PAGE_BASE]))
                note('commit n=%d after %d' % (n, prev), fl)
    # the interrupt hook: sprites shown / none shown
    isr = by['isr'][:1]
    cm0 = cm[0] if cm else None
    base_st = isr[0] if isr else cm0
    if base_st:
        for prev in (0, 1, NSPR):
            st = (base_st[0], base_st[1], base_st[2], base_st[3].copy())
            for i in range(prev):
                st[3].attr[i] = [9, 9, 0x10, 0xC0 | i, 0x80]
            st[3].page[V_PREV - PAGE_BASE] = prev
            fl, ns, info, R = _case(patch, rom, psite, memo, model, st, IRQ)
            if ns.shown() or ns.page[V_PREV - PAGE_BASE]:
                fl.append('sprites left shown after the interrupt')
            note('interrupt hook with %d shown' % prev, fl)
    ns0, sfl = run_setup(patch)
    sfl += setup_failures(patch, ns0)
    note('setup routine', sfl)
    # the page: the partial table and the image table against the Python tables
    pg = patch.page
    ok = True
    for i, (p, first) in enumerate(sorted(P.partial.items())):
        e = pg[PTAB2 - PAGE_BASE + 4 * i:PTAB2 - PAGE_BASE + 4 * i + 4]
        ok = ok and bytes(e) == bytes((p & 255, p >> 8, first, 0))
    for p, pid in P.pid_of.items():
        ok = ok and pg[PTAB - PAGE_BASE + ((p - GFX) >> 2)] == pid + 1
    note('page tables', [] if ok else ['table differs'])
    return c


def patch_mem(patch):
    """The snapshot's 64K the patch was made from (kept by make())."""
    return patch.mem


def _broken(patch, sym, new, off=0):
    q = copy.copy(patch)
    a = patch.syms[sym] - ROM_ORG + off
    code = bytearray(patch.rom_code)
    code[a:a + len(new)] = new
    q.rom_code = bytes(code)
    q.page = page_image(q.rom_code, patch.pid_of, patch.partial)
    return q


def negative_patches(patch):
    out = _negative_patches(patch)
    for _nm, q in out:
        q.ref = patch
    return out


def _negative_patches(patch):
    out = []
    for nm, site in (('begin site not applied (flag never set)', BEGIN), ('wrapper site not applied', WRAP),
                     ('partial site not applied', PART), ('flush site not applied', FLUSH),
                     ('commit site not applied (sprites never shown)', COMMIT),
                     ('interrupt site not applied (sprites stay up in menus)', IRQ)):
        q = copy.copy(patch)
        q.sites = [s for s in patch.sites if s[0] != site]
        out.append((nm, q))
    out.append(('sprites one pixel right', _broken(patch, 'neg_x', b'\x21', 1)))
    out.append(('ink offset cut to two bits', _broken(patch, 'neg_ink', b'\x03', 1)))
    out.append(('pattern half bit lost', _broken(patch, 'neg_n6', b'\x00')))
    out.append(('partial row count added instead of taken', _broken(patch, 'neg_rows', b'\x86')))
    q = copy.copy(patch)
    q.shift_adj = 1
    q.make(patch.mem)
    out.append(('patterns built one shift off', q))
    q = copy.copy(patch)
    first = sorted(patch.pid_of)[3]
    pid_of = dict(patch.pid_of)
    del pid_of[first]
    q.pid_of = pid_of
    q.page = page_image(q.rom_code, pid_of, patch.partial)
    out.append(('an image missing from the table', q))
    return out


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : majikazo (every draw-phase figure a hardware sprite; hooks, list and image table in a RAM page over slot 1)')
    ok, patch = build(str(z80), str(out), name, say)
    say('Colours   : %s' % COLOUR_NOTE)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figures noted via wrap'] or not c['figures noted via flush'] or not c['sprite pixels compared']:
            fails['no figure noted through the wrapper and the flush: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nm, q in negs:
            nc = verify(q, r, stop=min(quick or 1500, 1500))[0]
            if not any(k.endswith('!') for k in nc) and not any(k.endswith('FAIL!') for k in unit_tests(q, states)):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negs})
        runchecks.measured(runchecks.RUN, 'hook events compared with the original code and the plotter\'s own pixels',
                           sum(v for k, v in c.items() if k.startswith('events ')), sum(v for k, v in c.items() if k.endswith('!')))
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        fr = max(c['frames'], 1)
        say('Pace      : hook time minus the original draw time per frame: mean %.0f T, worst frame %d T at 3.5 MHz '
            '(negative = faster than the original); pass net mean %.0f T, worst %d T; frame 69888 T' % (
                c['hook T (3.5 MHz, patched minus original)'] / fr, c['frame hook T max'],
                c['pass net T sum'] / max(c['commits'], 1), c['pass net T max']))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d wrapper / %d part / %d flush events, %d figures noted (%d not: the game draws them), '
            '%d sprite pixels compared, %d sprites shown at most, %d interrupts (%d hid sprites) -> %s' % (
                os.path.basename(str(r)), c['frames'], c['passes'], c['events wrap'], c['events part'], c['events flush'],
                sum(v for k, v in c.items() if k.startswith('figures noted via')), c['figures not noted'],
                c['sprite pixels compared'], c['sprites shown max'], c['interrupts'], c['interrupts that hid sprites'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in sorted(c.items()):
            if k.startswith('original draw via'):
                say('            %s: %d' % (k, v))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
