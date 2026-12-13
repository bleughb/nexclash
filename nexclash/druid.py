"""Druid (Firebird, 1986, 48K) - engine 'druid': every figure and the spell shot as hardware sprites OVER the game's own
ULA drawing (overlay). Facts and decisions: games/druid.md; hooks: asm/druid_hooks.asm; places: docs/sites/druid.json.

The game draws, erases and copies figures itself, three copies of the play area (screen, back buffer, clean scenery), every
third frame: 7 figure slots through one plotter (OR into the buffer) and the spell shot through a second one, then two
buffer-to-screen copy loops. No instruction reads a figure's pixels or attributes for logic, so nothing is removed: the hooks
STAGE each figure at its plotter (slot, x, y, graphic) and, after both copy loops (update.commit), turn the staged set into
4 sprites of 16 x 16 per figure (the shot 1), one colour a figure type; every record not staged is hidden. A screen clear, a room
redraw and the spell window hide everything. The sprites sit exactly on the figure's ink, in front; the game's own pixels stay
on the ULA under them (the sprite colour shows, never the cell's). The sprite clip window is the play area (y 64-191, x 0-255).
Where the game wraps a figure's first byte to the previous row's right edge (x < 8) or its fourth to the next row (x >= 241) the
ULA keeps doing it and the sprite is clipped at the screen edge.

The verify runs the game's OWN plotters on a copy whose buffer reads 0 and takes the pixels they store as the truth of each plot;
at each commit the sprites must show exactly the union of the staged figures' pixels (inside the sprite rectangle), every sprite
pixel must be lit on the ULA, and the hooks must leave registers, memory (but the hook state), ports and the CPU speed as the
original instructions would.
"""
import collections
import copy
import os

from . import hooklib, hwaddr, runchecks, sitetable
from .detectors import is_druid      # noqa: F401  (the registry's detector)

T = sitetable.load('druid')
S = T.site
PLOT = S('plotter.entry')
FIG = S('local.figure.draw')
SHOT = S('local.missile.draw')
COMMIT = S('local.update.commit')
CLEAR = S('screen.clear')
COPIER = S('copier.entry')
MENU = S('local.menu.draw')
GFX = S('gfx.table')
V_STATE, V_SLOT, V_X, V_Y = S('local.var.state'), S('local.var.slot'), S('local.var.x'), S('local.var.y')
V_IDX, V_SHOT_IDX = S('local.var.idx_table'), S('local.var.shot_idx')
BUF = hwaddr.SCREEN + 0x2000                         # the back buffer: the play area's screen bytes + 0x1800
BUF_TO_SCREEN = 0x1800                               # not-address: distance of the buffer from the screen bytes it copies to
BUF_LEN = 0x1000                                     # not-address: the buffer's size, 128 pixel rows
ROM_ORG = 0x386E                                     # not-address: the alt ROM image's free area
ALT_PAGE = 24
NREC, RECLEN = 8, 16                                 # not-address: records 0-6 figures, 7 the shot; bytes each
STATE_LEN = NREC * RECLEN + 8                        # the records and the scratch bytes after them
NSPR = 29                                            # not-address: sprite ids used: 4 a figure record, 1 for the shot
SHOT_REC = 7
DEAD = 200                                           # not-address: stack bytes below SP a hook may leave different
CLIP = (0, 255, 64, 191)                             # sprite clip window: x1, x2, y1, y2 (the play area)
# sites: address -> (bytes replaced, hook symbol, kind). The hook resumes right after the replaced bytes.
SITES = {
    FIG: (5, 'h_fig', 'fig'),
    SHOT: (4, 'h_shot', 'shot'),
    COMMIT: (3, 'h_commit', 'commit'),
    CLEAR: (4, 'h_clear', 'clear'),
    COPIER: (4, 'h_copier', 'copier'),
    MENU: (5, 'h_menu', 'menu'),
}
HIDERS = ('clear', 'copier', 'menu')
# addresses inside a replaced run -> the instruction start of the original from which the game reaches them (None: never)
INTERIOR = {}
for _a, (_n, _s, _k) in SITES.items():
    for _i in range(1, _n):
        INTERIOR[_a + _i] = None
INTERIOR.update({FIG + 3: FIG, SHOT + 1: SHOT, SHOT + 3: SHOT + 1, CLEAR + 2: CLEAR, COPIER + 3: COPIER, MENU + 3: MENU})
CMP = hooklib.CMP
# the RET that ends the ROM interrupt routine: an interrupt between two instructions of the original run returns into the
# replaced run, in the patched game it lands in the hook instead, so such an arrival is not a jump into the site
ISR_RET = 0x52  # not-address: ROM address of the interrupt routine's RET
# palette offset by graphic index: (first index not below, offset); the last takes the rest. One colour a figure type.
PAL_RULES = [(16, 1), (18, 11), (20, 12), (22, 13), (32, 14), (40, 2), (48, 3), (56, 4), (64, 5), (72, 6), (80, 7), (88, 8),
             (96, 9), (107, 10)]
PAL_DEFAULT = 14
COLOURS = [0x00, 0xFC, 0xE3, 0xE0, 0xFF, 0xF0, 0x8B, 0x1F, 0xF3, 0xA0, 0xF8, 0x0F, 0xF4, 0xDF, 0x92, 0xB6]   # RGB332 by offset
TYPES = ['Druid 0-15 bright yellow', 'hooded 32-39 bright magenta', 'beetle 40-47 bright red', 'skeleton 48-55 white',
         'snake 56-63 orange', 'bat 64-71 violet', 'eye 72-79 bright cyan', 'slime 80-87 pink', 'demon 88-95 dark red',
         'flames and debris 96-106 orange-yellow', 'spell shots 16-17 blue-cyan, 18-19 orange-red, 20-21 pale cyan',
         'every other image grey']


def pal_of(idx):
    for ub, p in PAL_RULES:
        if idx < ub:
            return p
    return PAL_DEFAULT


def load_profile():
    from . import enginekit
    return enginekit.load_profile('druid')


class Patch:
    name = 'Druid figures and shots -> hardware sprites over the game\'s own pixels (altrom, staged then committed)'

    def __init__(self, prof=None, rom_code=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True                  # the game reads 5 printer-buffer bytes before writing them
        self.tail_addr = None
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
        self.sites = []
        for a, (n, sym, _k) in SITES.items():
            self.sites.append((a, bytes([0xC3]) + self.syms[sym].to_bytes(2, 'little') + bytes(n - 3)))
        self.extra_banks = {}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Druid patch expects the 48K snapshot')
        if not is_druid(snap):
            raise ValueError('Not the supported Druid snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a in range(V_STATE, V_STATE + STATE_LEN):    # the hook state: dead RAM (the game never touches it), start at 0
            ram[a - hwaddr.SCREEN] = 0
        for a, new in self.sites:
            ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
        snap.banks[5] = bytes(ram[0:hwaddr.BANK_SIZE])
        snap.banks[2] = bytes(ram[hwaddr.BANK_SIZE:2 * hwaddr.BANK_SIZE])
        snap.banks[0] = bytes(ram[2 * hwaddr.BANK_SIZE:3 * hwaddr.BANK_SIZE])
        self.extra_banks = {12: self.page + bytes(8192)}      # not-address: the alt ROM image's bank, 8K page + pad


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, None, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


# ---------------------------------------------------------------------------------------------
# The Next's side: registers, sprite attributes, patterns, palette, clip window
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self):
        self.nr = {}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)           # the sprite pattern memory is 16K
        self.patp = 0
        self.ports = []
        self.sel = 0                                     # NextReg select (port 0x243B)
        self.pal = {}
        self.pi = 0
        self.clip = [0, 255, 0, 191]
        self.ci = 0

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
        elif reg == 0x40:
            self.pi = val
        elif reg == 0x41:
            self.pal[self.pi] = val
        elif reg == 0x19:
            self.clip[self.ci] = val
            self.ci = (self.ci + 1) % 4
        elif reg == 0x1C and val & 2:
            self.ci = 0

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
        """Ink pixels of a visible 4-bit sprite in ULA coordinates, inside the sprite clip window."""
        out = set() if out is None else out
        a0, a1, a2, a3, a4 = self.attr[i]
        if not a3 & 0x80:
            return out
        if not (a3 & 0x40 and a4 & 0x80):
            out.add('not a 4-bit sprite')
            return out
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        x1, x2, y1, y2 = self.clip
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            p = base + j * 8
            for k in range(8):
                b = self.pat[p + k]
                if b:
                    for xx, v in ((x + 2 * k, b >> 4), (x + 2 * k + 1, b & 15)):
                        if v and x1 <= xx <= x2 and y1 <= y + j <= y2:
                            out.add((xx, y + j))
        return out


def screen_xy(a):
    return ((a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38))


def ula_addr(x, y):
    return hwaddr.SCREEN | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)


# ---------------------------------------------------------------------------------------------
# Machines: the original, the patched (alt ROM, hook state kept between events) and the truth run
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
    """The game's memory with the back buffer reading 0 (the truth run); the stack stays as it is."""

    def __init__(self, get, sp):
        _Ov.__init__(self, get)
        self.sp = sp

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if BUF <= a < BUF + BUF_LEN and not self.sp <= a <= self.sp + 1:
            return 0
        return self.get(a)


class _OvP(_Ov):
    """The patched machine: alt ROM below 0x4000, site bytes patched, the hook state from st."""

    def __init__(self, get, alt, psite, st):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.st, self.romw = alt, psite, st, 0

    def __getitem__(self, a):
        if a < hwaddr.SCREEN:
            return self.alt[a]
        v = self.psite.get(a)
        if v is not None:
            return v
        v = self.ov.get(a)
        if v is not None:
            return v
        if V_STATE <= a < V_STATE + STATE_LEN:
            return self.st[a - V_STATE]
        return self.get(a)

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
    while R[hooklib.PC] != stop:
        ops[mem[R[hooklib.PC]]]()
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


def run_setup(patch, ns):
    """The stub's set-up routine on the simulator: palette, clip window, sprites hidden and shown on."""
    from .simpool import machine
    from .z80n import install
    mem = bytearray(65536)
    org = patch.syms['setup']
    mem[org:org + len(patch.stub_extra)] = patch.stub_extra
    sim = machine(_rw(), mem, None, 's')
    install(sim, ns.nextreg)
    sim.set_tracer(_Ports(ns=ns))
    sim.registers[hooklib.SP] = GFX
    hooklib.call(sim, org)


def event(patch, pc, get, R, ns, st, alt, psite):
    """One hook from the state R (PC = pc) to its resume point, against the original instructions: -> (failures, hook T
    (patched minus original)). The patched hook changes ns (the Next's state) and st (the hook state, kept between events)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop = pc + SITES[pc][0]
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    p = _OvP(get, alt, psite, st)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    speed = ns.nr.get(7, 0)
    sp0 = R[hooklib.SP]
    iy, ir = (R[10], R[11]), R[13]
    bad = []

    def watch(Rg):                                       # interrupt safety after every hook instruction
        if (Rg[10], Rg[11]) != iy or Rg[13] != ir:
            bad.append('IY or I changed inside the hook')
        if Rg[hooklib.SP] < sp0 - DEAD:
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
    top = sp.registers[hooklib.SP]
    for a in set(o.ov) | set(p.ov):
        if V_STATE <= a < V_STATE + STATE_LEN:
            continue
        vo = o.ov.get(a, get(a))
        vp = p.ov.get(a, get(a))
        if top - DEAD <= a < top and (a in p.ov or a in o.ov):          # dead stack below the live SP
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    for a in range(V_STATE, V_STATE + STATE_LEN):
        if a in p.ov:
            st[a - V_STATE] = p.ov[a]
    return fl, sp.registers[25] - so.registers[25]


def truth(get, R):
    """What the game's own plotter stores for this call: run it from the state R (at the hook site, SP at the return address) on a
    copy whose buffer reads 0 and take the pixels it leaves. -> pixel set, or None when it did not finish."""
    from .simpool import machine
    sp = R[hooklib.SP]
    ret = get(sp) | get(sp + 1) << 8
    z = _Zero(get, sp)
    sim = machine(_rw(), z, list(R), 't')
    sim.set_tracer(_Ports(ports=[]))
    Rg, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not (Rg[hooklib.PC] == ret and Rg[hooklib.SP] == sp + 2):
        ops[mem[Rg[hooklib.PC]]]()
        n += 1
        if n > 100000:                                   # not-address: instruction budget of one plot
            return None
    out = set()
    for a, v in z.ov.items():
        if BUF <= a < BUF + BUF_LEN and v:
            x, y = screen_xy(a - BUF_TO_SCREEN)
            for k in range(8):
                if v >> (7 - k) & 1:
                    out.add((x + k, y))
    return out


# ---------------------------------------------------------------------------------------------
# One session: the Next's state and the hook state, the truth of every staged figure, the checks
# ---------------------------------------------------------------------------------------------

class Session:
    def __init__(self, patch, alt, psite, c, fail, lit=True):
        self.patch, self.alt, self.psite = patch, alt, psite
        self.c, self.fail, self.lit = c, fail, lit
        self.reset()

    def reset(self):
        self.ns = NextState()
        self.st = bytearray(STATE_LEN)
        run_setup(self.patch, self.ns)
        self.tr = {}                                     # record -> (wanted pixels, palette offset)
        self.upd_t = 0

    def ev(self, pc, get, R):
        kind = SITES[pc][2]
        fl, t = event(self.patch, pc, get, R, self.ns, self.st, self.alt, self.psite)
        for k in fl:
            self.fail('%s: %s' % (kind, k))
        self.c['hook T ' + kind] += t
        self.c['events ' + kind] += 1
        self.upd_t += t if kind != 'commit' else t // 8 + 200   # commit runs at 28 MHz: about 1/8 the time, plus the speed switch
        return not fl

    def staged(self, rec, want):
        got = bytes(self.st[rec * RECLEN:rec * RECLEN + 6])
        if got != bytes(want):
            self.fail('staged record %d is %s, expected %s' % (rec, got.hex(), bytes(want).hex()))

    def fig(self, get, R):
        """The figure plot at FIG: staging, and the truth pixels of the plot."""
        if not self.ev(FIG, get, R):
            return
        slot, x, y = get(V_SLOT), get(V_X), get(V_Y)
        idx = get(V_IDX + slot)
        g = GFX + 64 * idx
        sx, sy = x + 24, y + 75                          # sprite plane: ULA x - 8 + 32, y + 43 + 32
        self.staged(slot, (1, sx & 255, sx >> 8, sy, g & 255, g >> 8))
        tr = truth(get, R)
        if tr is None:
            self.fail('fig: truth run did not finish')
            return
        x0, y0 = x - 8, y + 43
        want = {p for p in tr if x0 <= p[0] < x0 + 24 and y0 <= p[1] < y0 + 21}
        out = tr - want
        if out and not (x < 8 or x >= 241):
            self.fail('fig: plot pixels outside the sprite rectangle at x %d' % x, (sorted(out)[:3],))
        self.c['wrapped pixels left to the ULA'] += len(out)
        self.c['plots with wrapped pixels'] += bool(out)
        if slot in self.tr:
            self.c['slot plotted twice'] += 1
        self.tr[slot] = (want, pal_of(idx))
        self.c['figure plots'] += 1
        self.c['sprite pixels expected'] += len(want)

    def shot(self, get, R):
        if not self.ev(SHOT, get, R):
            return
        hl, cc = R[hooklib.H] << 8 | R[hooklib.L], R[hooklib.C]
        idx = get(V_SHOT_IDX)
        g = GFX + 64 * idx
        col = hl & 31
        y0 = ((hl >> 8 & 0x18) << 3) | (hl >> 2 & 0x38) | (hl >> 8 & 7)
        x0 = col * 8
        sx, sy = x0 + 32, y0 + 32
        self.staged(SHOT_REC, (1, sx & 255, sx >> 8, sy, g & 255, g >> 8))
        if self.st[SHOT_REC * RECLEN + 6] != cc & 6:
            self.fail('shot: shift %d, expected %d' % (self.st[SHOT_REC * RECLEN + 6], cc & 6))
        tr = truth(get, R)
        if tr is None:
            self.fail('shot: truth run did not finish')
            return
        want = {p for p in tr if x0 <= p[0] < x0 + 16 and y0 <= p[1] < y0 + 8}
        out = tr - want
        if out and col != 31:
            self.fail('shot: pixels outside the sprite rectangle at column %d' % col, (sorted(out)[:3],))
        self.c['wrapped pixels left to the ULA'] += len(out)
        self.tr[SHOT_REC] = (want, pal_of(idx))
        self.c['shot plots'] += 1
        self.c['sprite pixels expected'] += len(want)

    def commit(self, get, R):
        """The update's end: sprites = the staged figures' pixels, every other sprite hidden, records consumed, pixels lit."""
        self.ev(COMMIT, get, R)
        ns, c = self.ns, self.c
        for rec in range(NREC):
            ids = range(4 * rec, 4 * rec + (1 if rec == SHOT_REC else 4))
            if rec in self.tr:
                want, pal = self.tr[rec]
            else:
                want, pal = set(), None
            got = set()
            for i in ids:
                ns.pixels(i, got)
                if (pal is not None) != ns.visible(i):
                    self.fail('commit: sprite %d %s' % (i, 'hidden for a staged figure' if pal is not None else 'shown for none'))
                elif pal is not None and ns.attr[i][2] >> 4 != pal:
                    self.fail('commit: sprite %d palette offset %d, expected %d' % (i, ns.attr[i][2] >> 4, pal))
            if got != want:
                self.fail('commit: record %d sprites != plot pixels (missing %s, extra %s)' % (
                    rec, sorted(want - got)[:3], sorted(got - want, key=str)[:3]))
            if rec in self.tr:
                c['sprites compared'] += 1
                c['sprite pixels compared'] += len(want)
            if self.lit:
                for x, y in got:
                    if isinstance(x, int) and not get(ula_addr(x, y)) & (0x80 >> (x & 7)):
                        self.fail('commit: sprite pixel not lit on the screen', (x, y, rec))
                        break
                c['sprite pixels lit on the screen'] += len(got)
            if self.st[rec * RECLEN]:
                self.fail('commit: record %d not consumed' % rec)
        for i in range(NSPR, 128):
            if ns.visible(i):
                self.fail('commit: sprite %d shown' % i)
        c['commits'] += 1
        c['update eq T max'] = max(c['update eq T max'], self.upd_t)
        c['update eq T sum'] += self.upd_t
        self.upd_t = 0
        self.tr = {}

    def hide(self, pc, get, R):
        self.ev(pc, get, R)
        shown = [i for i in range(128) if self.ns.visible(i)]
        if shown:
            self.fail('%s left sprites shown' % SITES[pc][2], (shown[:4],))
        if any(self.st[:NREC * RECLEN]):
            self.fail('%s left the records set' % SITES[pc][2])
        self.tr = {}
        self.upd_t = 0


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX on the original; an event at every figure plot, shot plot, commit and hide site: the patched hook against the
    original's instructions and the sprites against the plotters' own pixels. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    psite = _psite(patch)
    states = []
    seen = collections.Counter()

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.last = 0
            h.sess = Session(patch, alt, psite, c, h.fail)

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress and n % 1000 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k[:60] + '!'] += 1
            if len(ex[k[:60]]) < 5:
                ex[k[:60]].append((h.frame, k) + tuple(info))

        def get(h, a):
            m = h.mem
            return m.m[a] if hasattr(m, 'm') else m[a]

        def on_write(h, a, v, pc, mem):
            if a in psite:
                h.fail('game wrote a patch site', (a,))
            elif V_STATE <= a < V_STATE + STATE_LEN:
                h.fail('game wrote the hook state area', (a, pc))

        def before(h, pc):
            if pc in INTERIOR and INTERIOR[pc] != h.last and h.last != ISR_RET:
                h.fail('jump into a patched instruction', (pc, h.last))
            h.last = pc
            if pc in SITES:
                h.event(pc)

        def keep(h, kind, key):
            if collect and seen[(kind, key)] < (1 if kind == 'fig' else 2) and sum(1 for s in states if s[0] == kind) < collect:
                seen[(kind, key)] += 1
                states.append((kind, list(h.R), bytes(h.get(a) for a in range(65536))))

        def event(h, pc):
            kind, s, R, get = SITES[pc][2], h.sess, h.R, h.get
            if kind == 'fig':
                h.keep(kind, get(V_SLOT))
                s.fig(get, R)
            elif kind == 'shot':
                h.keep(kind, 0)
                s.shot(get, R)
            elif kind == 'commit':
                h.keep(kind, 0)
                s.commit(get, R)
            else:
                h.keep(kind, 0)
                s.hide(pc, get, R)

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Unit cases: shapes and positions the recording does not reach; every hide hook with sprites shown
# ---------------------------------------------------------------------------------------------

def _plot(sess, st, slot, x, y, idx):
    """The game's own plotter from its entry for (slot, x, y, graphic idx), then the figure hook's event. -> reached the hook."""
    from .simpool import machine
    kind, R, mem = st
    m = bytearray(mem)
    m[V_IDX + slot] = idx
    ov = _Ov(m.__getitem__)
    R0 = list(R)
    sp = R0[hooklib.SP]
    ret = m[sp] | m[sp + 1] << 8
    R0[hooklib.PC], R0[hooklib.A], R0[hooklib.D], R0[hooklib.E] = PLOT, slot, y, x
    sim = machine(_rw(), ov, R0, 'u')
    sim.set_tracer(_Ports(ports=[]))
    ops, mm, Rg = sim.opcodes, sim.memory, sim.registers
    for _ in range(100000):                              # not-address: instruction budget of one plot
        pc = Rg[hooklib.PC]
        if pc == FIG:
            sess.fig(ov.__getitem__, list(Rg))
            return True
        if pc == ret and Rg[hooklib.SP] == sp + 2:
            return False
        ops[mm[pc]]()
    sess.fail('unit: plotter did not finish')
    return False


def _shot(sess, st, col, y, cc, idx):
    kind, R, mem = st
    m = bytearray(mem)
    m[V_SHOT_IDX] = idx
    R2 = list(R)
    a = ula_addr(col * 8, y)
    R2[hooklib.H], R2[hooklib.L], R2[hooklib.C] = a >> 8, a & 255, cc
    sess.shot(m.__getitem__, R2)


def _commit(sess, st):
    sess.commit(bytearray(st[2]).__getitem__, st[1])


def _hide(sess, pc, st, speed):
    sess.ns.nr[7] = speed
    for i in range(NSPR):                                 # every sprite shown first
        sess.ns.attr[i] = [9, 9, 0, 0xC0 | (i & 63), 0x80]
    sess.hide(pc, bytearray(st[2]).__getitem__, st[1])
    sess.ns.nr[7] = 0


def unit_tests(patch, states, neg=True, quick=False):
    c = collections.Counter()
    ex = c.ex = []
    alt = _alt(patch)
    psite = _psite(patch)
    figs = [s for s in states if s[0] == 'fig']
    shots = [s for s in states if s[0] == 'shot']
    comms = [s for s in states if s[0] == 'commit']
    hides = {k: [s for s in states if s[0] == k] for k in HIDERS}

    def fail(k, info=()):
        c['unit FAIL!'] += 1
        if len(ex) < 40:
            ex.append('%s %s' % (k, info))
    sess = Session(patch, alt, psite, c, fail, lit=False)
    if not figs or not comms:
        fail('no captured figure or commit state: the recording does not reach them')
        return c
    f0, k0 = figs[0], comms[0]
    # 1. every slot, graphics across the families, positions at the screen edges, hidden plots, cache hits and misses
    sess.reset()
    n = 0
    for slot in range(7):
        for idx in (0, 15, 32, 106, 111, 33):
            n += 1
            _plot(sess, f0, slot, 100, 60, idx)
            _commit(sess, k0)
    for x in (1, 7, 8, 100, 240, 241, 247):
        for y in (1, 20, 21, 148):
            for idx in (5, 70):
                _plot(sess, f0, 0, x, y, idx)
                _commit(sess, k0)
                n += 1
    for x, y in ((0, 50), (248, 50), (255, 50), (100, 0), (100, 149), (100, 255)):
        if _plot(sess, f0, 2, x, y, 40):
            fail('hidden plot reached the figure site', (x, y))
        _commit(sess, k0)
    c['plot cases'] = n
    # 2. 7 figures and a shot at once; four monsters change graphic together; the same set again (all cache hits); then none
    sess.reset()
    sset = shots[0] if shots else None
    for rnd, ids in enumerate(((3, 40, 50, 60, 70, 80, 90), (3, 41, 51, 61, 71, 80, 90), (3, 41, 51, 61, 71, 80, 90), None)):
        if ids:
            for slot, idx in enumerate(ids):
                _plot(sess, f0, slot, 20 + 30 * slot, 40 + 15 * slot, idx)
            if sset:
                _shot(sess, sset, 5, 100, 2, 16 + rnd)
        _commit(sess, k0)
        c['multi rounds'] += 1
    # 3. the shot: every graphic, shifts, columns, rows; the wrap at column 31
    sess.reset()
    for idx in range(16, 22):
        for cc in (0, 1, 2, 4, 6, 230, 231):
            for col, y in ((0, 64), (15, 100), (30, 191 - 7), (31, 120)):
                if sset:
                    _shot(sess, sset, col, y, cc, idx)
                    _commit(sess, k0)
                    c['shot cases'] += 1
    # 4. hide hooks with sprites shown (all four CPU speeds) and with a staged, uncommitted set
    for kind in HIDERS:
        for st in hides[kind][:3]:
            for speed in range(4):
                sess.reset()
                for slot in (0, 3):
                    _plot(sess, f0, slot, 50, 80, 10 + slot)
                _commit(sess, k0)
                _plot(sess, f0, 1, 90, 60, 33)       # staged, not committed
                pc = {'clear': CLEAR, 'copier': COPIER, 'menu': MENU}[kind]
                _hide(sess, pc, st, speed)
                c['hide cases ' + kind] += 1
    # 5. the asm's tables are the python tables
    code, syms = patch.rom_code, patch.syms
    a = syms['paltab'] - ROM_ORG
    want = bytes(b for ub, p in PAL_RULES for b in (ub, p)) + bytes((0, PAL_DEFAULT))
    c['palette table'] += 1
    if code[a:a + len(want)] != want:
        fail('asm palette table differs')
    sc = patch.stub_extra[syms['colours'] - syms['setup']:][:16]
    c['colour table'] += 1
    if sc != bytes(COLOURS):
        fail('asm colour table differs')
    ns = NextState()
    run_setup(patch, ns)
    c['setup'] += 1
    if [ns.pal.get(n * 16 + 1) for n in range(16)] != COLOURS or ns.clip != list(CLIP) or ns.nr.get(0x15) != 1 or ns.nr.get(0x4B) != 0:
        fail('setup: palette, clip window or sprite enable wrong', (ns.clip,))
    for k in [k for k in c if k.endswith('FAIL!')]:
        pass
    c['  examples'] = 0
    for e in ex:
        c['  ' + e] += 1
    return c


def _broken(patch, sym, new, off=0):
    q = copy.copy(patch)
    a = patch.syms[sym] - ROM_ORG + off
    code = bytearray(patch.rom_code)
    code[a:a + len(new)] = new
    q.rom_code = bytes(code)
    page = bytearray(patch.page)
    page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
    q.page = bytes(page)
    return q


def _no_site(patch, pc):
    q = copy.copy(patch)
    q.sites = [s for s in patch.sites if s[0] != pc]
    return q


def negative_patches(patch):
    return [('sprites one pixel right', _broken(patch, 'h_fig.neg_x', b'\xC6\x19')),
            ('sprites one row low', _broken(patch, 'h_fig.neg_y', b'\xC6\x4C')),
            ('staged record never consumed', _broken(patch, 'h_commit.neg_clr', b'\x00\x00')),
            ('unstaged records not hidden', _broken(patch, 'h_commit.neg_hide', b'\x00\x00\x00')),
            ('commit leaves the CPU at 28 MHz', _broken(patch, 'h_commit.neg_spd', b'\xF1\x00\x00\x00')),
            ('hide-all keeps the records', _broken(patch, 'hide_all.neg_all', b'\x00\x00')),
            ('graphic cache ignores the low byte', _broken(patch, 'show_rec.neg_cache', b'\xBF')),
            ('x bit 8 lost in the attributes', _broken(patch, 'show_rec.neg_pal', b'\x00')),
            ('ink lost in the pattern table', _broken(patch, 'nibtab', b'\x00\x00', 2)),
            ('wrong palette offset for the Druid', _broken(patch, 'paltab', b'\x05', 1)),
            ('figure site not applied', _no_site(patch, FIG)),
            ('shot site not applied', _no_site(patch, SHOT)),
            ('commit site not applied', _no_site(patch, COMMIT)),
            ('screen clear site not applied', _no_site(patch, CLEAR)),
            ('room redraw site not applied', _no_site(patch, COPIER)),
            ('spell window site not applied', _no_site(patch, MENU))]


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : druid (figures and spell shot as sprites over the game\'s own plots, staged at the plotters, shown after the copy loops)')
    ok, patch = build(str(z80), str(out), name, say)
    say('Colours   : %s' % '; '.join(TYPES))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=24)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure plots'] or not c['sprite pixels compared'] or not c['commits']:
            fails['no figure plotted or committed: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        for e in u.ex:
            say('Unit fail : %s' % e[:300])
        negs = negative_patches(patch)
        missed = []
        for nm, q in negs:
            nc = verify(q, r, stop=min(quick or 1000, 1000))[0]
            if not any(k.endswith('!') for k in nc) and not any(k.endswith('FAIL!') for k in unit_tests(q, states)):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negs})
        runchecks.measured(runchecks.RUN, 'staged plots and commits compared with the plotters\' own pixels', c['figure plots'] + c['shot plots'], sum(
            v for k, v in c.items() if k.endswith('!')))
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        cm = max(c['commits'], 1)
        say('Pace      : per update (3 frames, 209664 T at 3.5 MHz): staging+hide hooks %d T, commit %d T at 28 MHz; 3.5 MHz equivalent mean %d T, '
            'worst %d T' % ((c['hook T fig'] + c['hook T shot']) // cm, c['hook T commit'] // cm, c['update eq T sum'] // cm,
                            c['update eq T max']))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d figure plots, %d shot plots, %d commits, %d sprite pixels compared, %d lit on the screen, '
            '%d wrapped pixels left to the ULA -> %s' % (
                os.path.basename(str(r)), c['frames'], c['figure plots'], c['shot plots'], c['commits'], c['sprite pixels compared'],
                c['sprite pixels lit on the screen'], c['wrapped pixels left to the ULA'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
