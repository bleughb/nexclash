"""Navy SEALs (Ocean, 1989, 128K) engine 'navy_seals': every figure the game's drawer draws becomes 4-bit hardware
sprites. Facts, design, evidence: games/navy_seals.md; hooks: asm/navy_seals_hooks.asm; sites: docs/sites/navy_seals.json.

The game draws all its figures (the player, the enemies, the bullets and their shadows, vehicles) with one drawer
(plotter.entry): a depth-sorted list of 23 entries walked with SP, each drawn masked, mirrored or unmasked, 1-3 bytes
wide, interrupts off. The hooks run the game's own drawing code on each drawn entry with the screen's slot mapped to
scratch pages (over 0x00 and over 0xFF, which give the entry's sprites; or once over a page never read when the
pattern cache holds all of them), so the screen keeps the scenery and the figures are sprites in the game's depth
order. The whole drawer runs at 28 MHz in one pace window whose target is the original's time from the list. The
door-frame mode (local.mode) and an entry that cannot be sprites are drawn as the original does. The start is the
loader's own: the snapshot waits for a key at the loader stub, which jumps to start.entry; the build starts there.
"""
import collections
import os

from . import enginekit, hooklib, hwaddr, sitetable, z80tonex
from .detectors import is_navy_seals  # noqa: F401  (the engine's detector lives with the others)

T = sitetable.load('navy_seals')
CMP = tuple(hooklib.CMP_R)
ROM_ORG = 0x386E                    # not-address: the 48K ROM's free 0xFF bytes, where the alt ROM stubs go
ALT_PAGE = 24                       # the alt ROM image's source page (bank 12)
HP, JK, ZP, FP = 26, 27, 28, 29     # hook page (slot 0); scratch pages: never read, pixels 0x00, pixels 0xFF
GP2, GP3 = 10, 11                   # the game's slot 2 (screen) and slot 3 pages
SLOT = 0x2000                       # not-address: an MMU slot's size (8K)
RAM = hwaddr.SCREEN                 # the ROM's end, RAM's start
SLOT2, SLOT3 = 2 * SLOT, 3 * SLOT   # the scratch pages' windows
BANK2 = 2 * hwaddr.BANK_SIZE        # bank 5 ends, bank 2 starts
TAIL_ADDR = T.site('start.tail')
ENTRY = T.site('start.entry')
DRAW = T.site('plotter.entry')
NEXT = T.site('local.draw.next')
BODY = T.site('local.draw.body')
DONE = T.site('local.draw.done')
SKIP = T.site('local.draw.skip')
EXIT = T.site('plotter.exit')
STILL = T.site('local.still.entry')
MAP = T.site('local.maproom.entry')
WIPE = T.site('local.wipe.entry')
IRQ = T.site('irq.handler')                      # the event: every interrupt, entered through s_vec when patched
VECTOR = T.site('irq.vector') + 2                # the word the Next reads (I = 0x92, the bus 0xFF)
LIST = T.site('local.draw.list')
MODE = T.site('local.mode')
PLAYER = T.site('local.player.buffer')
BUILD = T.site('local.player.build')
NAMES = {STILL: 'still', MAP: 'map room', BUILD: 'player build', IRQ: 'interrupt'}
NENTRY, ESIZE = 23, 6               # not-address: the list's entries (the drawer's LD B,23) and their size
MAXR, NSPR, NBAND = 64, 63, 24      # asm MAXR, NSPR, NBAND
T_LINE, LINES = 228, 311            # not-address: 128K video timing (T a line at 3.5 MHz, lines a frame)
V_T128, V_PACE = 0x1700 + 11, 0x1700 + 40   # not-address: asm v_t128, HLIB_V_PACE (page HP)
PUBLISHER = 'Ocean, 1989'
TITLE = 'Navy SEALs'
CLIP = (16, 239, 0, 191)    # asm CLIP_*: the sprite clip window, the play area (columns 0, 1, 30, 31 black on black)
TYPES = {1: 'player', 2: 'one-byte figure', 3: 'figure', 4: 'shadow'}    # palette offset -> figure type (asm PAL_*)
COLOURS_RGB = {'player': 0x16, 'one-byte figure': 0x1F, 'figure': 0x16, 'shadow': 0x16}   # asm COL_* (RRRGGGBB): the original's
# the sites: (name, hook symbol) - each JP into its alt ROM stub
HOOKS = (('plotter.entry', 's_draw'), ('local.draw.next', 's_next'), ('local.draw.done', 's_done'),
         ('plotter.exit', 's_exit'), ('local.still.entry', 's_still'), ('local.maproom.entry', 's_map'),
         ('local.player.build', 's_bld'))
# a patched instruction's bytes after the JP: the original's next instructions there are sequels (run right after
# the site, so counted with it); the others are operand bytes no jump may reach
SEQUELS = {NEXT + 1: NEXT, NEXT + 2: NEXT, DONE + 1: DONE, STILL + 1: STILL, STILL + 2: STILL, MAP + 3: MAP}
INTERIORS = tuple(sorted({a + k for a in (DRAW, NEXT, DONE, EXIT, STILL, MAP) for k in (1, 2)} | set(SEQUELS) |
                        {BUILD + k for k in (1, 2, 3)}))
HALTS = {0x6A54: 'screen clear', 0xBE35: 'map room', 0xCD58: 'text screen', 0x715D: 'still', 0x7326: 'end sequence'}  # not-address: evidence, counted only
DECISIONS = {'figures': 'every entry of the drawer\'s list as 4-bit sprites from the game\'s own drawing code',
             'depth': 'the list order (the game\'s own sort): later entries on higher sprite numbers',
             'colours': 'the original\'s on-screen colours (owner 2026-12-19): player, figures and the bullets\' shadows '
                        'cyan, bullets bright cyan; mask holes black as the original shows them (owner 2026-12-19 "do A")',
             'scenery': 'ULA: scenery, HUD, score and text unchanged',
             'off': 'door-frame mode, still pictures and the map room: sprites off',
             'pace': 'ORIGINAL: the drawer at 28 MHz in one pace window, its target the original\'s time from the list'}


def load_profile():
    return enginekit.load_profile('navy_seals')


# ---- the start: the loader stub's own path to start.entry --------------------------------------------------------

_PREP = {}


def entry_snapshot(source):
    """Run the loader snapshot (its stub waits for a key, then jumps to start.entry) until start.entry. -> a
    z80tonex.Z80Snapshot of that state."""
    import tempfile
    from skoolkit.simutils import get_state
    from skoolkit.snapshot import write_snapshot
    from .simrun import free_run
    key = os.path.abspath(str(source))
    if key not in _PREP:
        n, sim = free_run(str(source), 50, None, keys='0-:SPACE', stop_pc=ENTRY)
        if sim.registers[24] != ENTRY:
            raise ValueError('Navy SEALs: the loader stub never reached start.entry')
        ram, regs, state, machine = get_state(sim)
        fd, path = tempfile.mkstemp(suffix='.z80')
        os.close(fd)
        try:
            write_snapshot(path, ram, regs, state, machine)
            _PREP[key] = open(path, 'rb').read()
        finally:
            os.remove(path)
    fd, path = tempfile.mkstemp(suffix='.z80')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(_PREP[key])
        return z80tonex.Z80Snapshot(path)
    finally:
        os.remove(path)


def _put(snap, addr, data):
    bank = 5 if addr < BANK2 else 2
    off = addr - (hwaddr.BANK_SIZE if bank == 5 else BANK2)
    b = bytearray(snap.banks[bank])
    b[off:off + len(data)] = data
    snap.banks[bank] = bytes(b)


def _get(snap, addr, n):
    bank = 5 if addr < BANK2 else 2
    off = addr - (hwaddr.BANK_SIZE if bank == 5 else BANK2)
    return bytes(snap.banks[bank][off:off + n])


class Plain:
    """The plain build's patch: the start state at start.entry, nothing else changed."""
    name = 'Navy SEALs (original graphics)'
    sites = []
    stub_extra = b''
    setup_call = None
    hook_page_data = b''
    extra_banks = {}
    uses_printer_buffer = True
    keep_printer_buffer = True          # NEXLOAD leaves its own bytes in the printer buffer, which the game reads

    def __init__(self, source):
        self.source = source
        self.tail_addr = TAIL_ADDR

    def apply(self, snap):
        snap.__dict__.update(entry_snapshot(self.source).__dict__)


class Patch:
    """The sites, the alt ROM image (stubs at ROM_ORG, then the start-up tail's register block), the hook page (HP:
    tables, code, variables, stack), the scratch pages (ZP, FP) and the setup the stub calls."""
    uses_printer_buffer = True
    keep_printer_buffer = True          # NEXLOAD leaves its own bytes in the printer buffer, which the game reads
    hook_page_data = b''

    def __init__(self, source=None):
        h = load_profile()['hooks']
        self.source = source
        self.name = 'Navy SEALs hardware sprites'
        self.syms = s = {k: int(v, 16) for k, v in h['syms'].items()}
        self.code = bytes.fromhex(h['rom'])
        self.hcode = bytes.fromhex(h['hpage'])
        if s['s_draw'] != ROM_ORG or s['rom_end'] != ROM_ORG + len(self.code) or len(self.hcode) > 0x14FC:   # not-address: asm LADDR
            raise ValueError('Navy SEALs: the profile\'s blocks do not match its symbols')
        self.regblock = (ROM_ORG + len(self.code) + 15) & ~15
        rom = z80tonex.rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 32]):
            raise ValueError('Navy SEALs: the alt ROM stubs\' range is not free (0xFF) in the 48K ROM')
        self.altrom = self.altrom0 = (ROM_ORG, self.regblock + 32)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.tail_addr = TAIL_ADDR
        self.setup_call = z80tonex.STUB_ORG + 0x1000
        self.stub_extra = bytes.fromhex(h['setup'])
        if s['setup'] != self.setup_call:
            raise ValueError('Navy SEALs: setup is not assembled for the stub\'s place')
        page = bytearray(rom[SLOT:RAM])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.code)] = self.code
        self.page = bytes(page)
        self.hpage = self.hcode + bytes(8192 - len(self.hcode))
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192), HP // 2: self.hpage + bytes(8192),
                            ZP // 2: bytes(8192) + scratch_page(0xFF)}
        self.tgt = tuple(self.hpage[s['TGT']:s['TGT'] + 32])
        self.sites = []
        for name, sym in HOOKS:
            old = T.expected(name)[:3]
            self.sites.append((T.site(name), old, bytes((0xC3, s[sym] & 255, s[sym] >> 8))))
        self.sites.append((VECTOR, T.expected('irq.vector')[2:], bytes((s['s_vec'] & 255, s['s_vec'] >> 8))))

    def apply(self, snap):
        if not is_navy_seals(snap):
            raise ValueError('Navy SEALs: not the supported loader snapshot (docs/sites/navy_seals.json)')
        if self.source is not None:
            snap.__dict__.update(entry_snapshot(self.source).__dict__)
        for addr, old, new in self.sites:
            if _get(snap, addr, len(old)) != old:
                raise ValueError('Navy SEALs: the bytes at %04X are not the game\'s' % addr)
            _put(snap, addr, new)


def build(source, destination):
    patch = Patch(source)
    return patch, z80tonex.convert(str(source), str(destination), quiet=True, patch=patch, keep_printer_buffer=True)


def boot_check(nex, source, patch):
    """Boot the .nex in the Next model, with and without NEXLOAD's leftovers: registers (R included), RAM (the sites
    patched, the tail's bytes excepted) and both alt ROM images at start.entry. -> problems"""
    import copy
    from . import nextboot
    s = entry_snapshot(source)
    want = bytearray(s.banks[5] + s.banks[2] + s.banks[s.port7ffd & 7])
    if patch is None:
        tail = z80tonex.build_tail(s, TAIL_ADDR)
    else:
        for addr, old, new in patch.sites:
            want[addr - hwaddr.BANK_SIZE:addr - hwaddr.BANK_SIZE + len(new)] = new
        tail = z80tonex.build_tail(s, TAIL_ADDR, patch.slot1, True)
        rom_patch = copy.copy(patch)
        page = bytearray(patch.page)
        page[patch.regblock - 0x2000:patch.regblock - 0x2000 + len(tail[3])] = tail[3]
        rom_patch.page = bytes(page)
    bad = []
    for nl in (False, True):
        try:
            st = nextboot.boot(str(nex), ENTRY, nexload=nl, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append(('boot never reached start.entry', nl, str(e)[:160]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda hi, lo: R[hi] * 256 + R[lo]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11),
               "BC'": w(18, 19), "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14],
               'R': R[15], 'IM': R[27], 'IFF': bool(R[26])}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy,
               "BC'": s.bc_, "DE'": s.de_, "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i,
               'R': s.r, 'IM': s.im, 'IFF': bool(s.iff1)}
        bad += [('register at start.entry', nl, k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        lo, hi = TAIL_ADDR, TAIL_ADDR + len(tail[0])
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != want[a - hwaddr.SCREEN] and not lo <= a < hi]
        if diffs:
            bad.append(('RAM at start.entry differs', nl, len(diffs), ['%04X' % a for a in diffs[:6]]))
        if patch is not None:
            for n, img in ((0, nextboot.alt_image0(rom_patch)), (1, nextboot.alt_image(rom_patch))):
                if bytes(st['alt'][n]) != bytes(img):
                    bad.append(('alt ROM image differs', nl, n))
            bad += [('ROM access', nl, x) for x in st['bad']]
    return bad


def scratch_page(fill):
    """A scratch page as the build has it: the pixels `fill`, the rest 0."""
    return bytes([fill]) * (hwaddr.SCREEN_END + 1 - hwaddr.SCREEN) + bytes(SLOT - (hwaddr.SCREEN_END + 1 - hwaddr.SCREEN))


def new_pages():
    return {JK: bytearray(SLOT), ZP: bytearray(scratch_page(0)), FP: bytearray(scratch_page(0xFF))}


def variant(flags):
    """The drawer's dispatch -> TGT index: 0 not drawn; masked 1-3, mirrored 4-6, unmasked 7-9 (1, 2, 3 bytes)."""
    if flags & 0x81 == 0x01:
        return 0
    k = 7 if flags & 0x81 == 0x81 else 4 if flags & 0x80 else 1
    return k + (2 if flags & 0x04 else 0 if flags & 0x40 else 1)


def target128(tgt, get):
    """The original's time of a drawer call from its list, as tgt_add adds it (1/128 lines, 16 bits)."""
    t = tgt[0] | tgt[1] << 8
    for i in range(NENTRY):
        e = LIST + ESIZE * i
        k = 2 + 3 * variant(get(e))
        rows = get(e + 1) or 256
        t += (tgt[k] | tgt[k + 1] << 8) + rows * tgt[k + 2]
    return t & 0xFFFF


# ---- the Next side: NextReg, sprite attributes and patterns -------------------------------------------------------

class NextState:
    def __init__(self, speed=0):
        self.nr = {0x07: speed, 0x15: 0x00, 0x50: 0xFF, 0x52: GP2, 0x53: GP3}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.patp = 0
        self.slot = 0
        self.ai = 0
        self.sel = 0
        self.ports = []
        self.R = None
        self.real = 0.0
        self.t_last = 0
        self.protect = set()
        self.overwritten = 0
        self.clip, self.ci = [0, 255, 0, 191], 0

    def clock(self, R, line):
        """Time from now on follows R's T count at the NR 7 clock (28 MHz: 8x); the video line starts at `line`."""
        self.R, self.t_last, self.real = R, R[25], float(line * T_LINE)

    def _sync(self):
        if self.R is not None:
            s = self.nr.get(7, 0) & 3
            self.real += (self.R[25] - self.t_last) / (8.0 if s == 3 else float(1 << s))
            self.t_last = self.R[25]

    def line(self):
        self._sync()
        return int(self.real // T_LINE) % LINES

    def nr_read(self, reg):
        if reg in (0x1E, 0x1F):
            n = self.line()
            return n >> 8 if reg == 0x1E else n & 255
        return self.nr.get(reg, 0)

    def nextreg(self, reg, val):
        if reg == 7:
            self._sync()
        self.nr[reg] = val
        if reg == 0x1C and val & 2:
            self.ci = 0
        elif reg == 0x19:
            self.clip[self.ci] = val
            self.ci = (self.ci + 1) & 3
        if reg == 0x34:
            self.slot, self.ai = val & 0x7F, 0
        elif 0x35 <= reg <= 0x39:
            self.attr[self.slot][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            a = self.patp & 0x3FFF
            if a >> 7 in self.protect and self.pat[a] != val:
                self.overwritten += 1
            self.pat[a] = val
            self.patp += 1
        elif port & 0xFF == 0x57:
            self.attr[self.slot][self.ai] = val
            self.ai += 1
            if self.ai == 5 or (self.ai == 4 and not self.attr[self.slot][3] & 0x40):
                self.slot, self.ai = (self.slot + 1) & 0x7F, 0
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
            self.slot, self.ai = val & 0x7F, 0
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def shown_patterns(self):
        """The 128-byte pattern blocks the visible sprites show now."""
        if not self.nr.get(0x15, 0) & 1:
            return set()
        return {(a[3] & 0x3F) * 2 + (1 if a[4] & 0x40 else 0) for a in self.attr if a[3] & 0x80}

    def shown(self):
        return sum(1 for a in self.attr if a[3] & 0x80) if self.nr.get(0x15, 0) & 1 else 0

    def render(self):
        """{(x, y): (type, 'ink' | 'black')} of the visible sprites inside the 256 x 192 screen, sprite 127 on top;
        a sprite not in the 4-bit 5-byte form or of an unknown palette offset: ('?', ...)."""
        out = {}
        if not self.nr.get(0x15, 0) & 1:
            return out
        cx1, cx2, cy1, cy2 = self.clip
        for a0, a1, a2, a3, a4 in self.attr:
            if not a3 & 0x80:
                continue
            x = a0 + (a2 & 1) * 256 - 32
            y = a1 + (a4 & 1) * 256 - 32
            if not (a3 & 0x40 and a4 & 0x80) or a2 & 0x0E or a4 & 0x3E:
                out[('?', x, y)] = ('?', 'form')
                continue
            kind = TYPES.get(a2 >> 4, '?')
            base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                for k in range(8):
                    b = self.pat[base + j * 8 + k]
                    for h, v in ((0, b >> 4), (1, b & 15)):
                        if v and cx1 <= x + 2 * k + h <= cx2 and cy1 <= y + j <= min(cy2, 191):
                            out[(x + 2 * k + h, y + j)] = (kind, {1: 'ink', 2: 'black'}.get(v, '?%d' % v))
        return out


# ---- the machines an event runs on ---------------------------------------------------------------------------------

class _Ov:
    """The original: a 64K view of the live memory; writes stay in ov (ROM writes dropped)."""

    def __init__(self, get, fill=None):
        self.get, self.ov, self.fill = get, {}, fill

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if self.fill is not None and hwaddr.SCREEN <= a <= hwaddr.SCREEN_END:
            return self.fill
        return self.get(a)

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: slot 0 the alt ROM image or HP (NR 0x50), slot 1 the alt ROM image, slots 2 and 3 the
    game's pages or scratch pages (NR 0x52, 0x53), the sites patched."""

    def __init__(self, get, alt, psite, ns, hp, pages):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.ns, self.hp, self.pages = alt, psite, ns, hp, pages
        self.romw = 0
        self.nr = ns.nr

    def __getitem__(self, a):
        if a < RAM:
            if a < 0x2000 and self.nr[0x50] == HP:
                return self.hp[a]
            return self.alt[a]
        if a < BANK2:
            pg = self.nr[0x52] if a < SLOT3 else self.nr[0x53]
            if pg != (GP2 if a < SLOT3 else GP3):
                return self.pages[pg][a & (SLOT - 1)]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < RAM:
            if a < 0x2000 and self.nr[0x50] == HP:
                self.hp[a] = v
            else:
                self.romw += 1
        elif a < BANK2 and (self.nr[0x52] if a < SLOT3 else self.nr[0x53]) != (GP2 if a < SLOT3 else GP3):
            self.pages[self.nr[0x52] if a < SLOT3 else self.nr[0x53]][a & (SLOT - 1)] = v
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            return self.ns.nr_read(self.ns.sel)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _run(sim, stop, limit=3000000, sp=None):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop or (sp is not None and R[12] != sp):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def alt_rom(patch):
    from . import nextboot
    return bytes(nextboot.alt_image(patch))


# ---- what the hooks must make of the list: the plan, the truth ------------------------------------------------------

def _down(h, l):
    if h & 7 == 0:
        h -= 8
        l += 32
        if l > 255:
            l -= 256
            h += 8
    return h, l


def entry_lines(flags, rows, scr):
    """-> (width, [line addresses], [shadow line addresses]) as the drawer walks them (rows 0 = 256)."""
    w = 3 if flags & 0x04 else 1 if flags & 0x40 else 2
    h, l = scr >> 8, scr & 255
    lines = []
    for _ in range(rows or 256):
        lines.append(h << 8 | l)
        h = (h + 1) & 255
        lines.append(h << 8 | l)
        h = (h + 1) & 255
        h, l = _down(h, l)
    hatch = []
    if flags & 0xC5 == 0x40:
        for _ in range(2):
            l += 32
            if l > 255:
                l -= 256
                h = (h + 8) & 255
        for _ in range(4):
            h = (h + 1) & 255
            h, l = _down(h, l)
        hatch = [h << 8 | l, ((h + 1) & 255) << 8 | l]
    return w, lines, hatch


def _xy(a):
    return (a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38)


def _bands(lines, w):
    out = []
    for a in lines:
        x, y = _xy(a)
        if out and out[-1][1] < 16 and out[-1][3] + out[-1][1] == y and out[-1][2] == x:
            out[-1][1] += 1
        else:
            out.append([a, 1, x, y, w])
    return out


def plan(get):
    """The list as the hooks must treat it: [(entry address, flags, rows, graphic, 'skip' | 'sprite' | 'ula',
    width, lines, shadow lines, type)]; mode non-zero: every drawn entry 'ula'."""
    out, nspr = [], 0
    mode = get(MODE)
    for i in range(NENTRY):
        e = LIST + ESIZE * i
        flags, rows = get(e), get(e + 1)
        gfx, scr = get(e + 2) | get(e + 3) << 8, get(e + 4) | get(e + 5) << 8
        if flags & 0x81 == 0x01:
            out.append((e, flags, rows, gfx, 'skip', 0, [], [], None))
            continue
        w, lines, hatch = entry_lines(flags, rows, scr)
        kind = 'player' if gfx == PLAYER else 'one-byte figure' if w == 1 else 'figure'
        ok = not mode and 0 < rows <= MAXR and not SLOT2 <= gfx < SLOT3     # a graphic under the scratch pages: ULA
        ok = ok and all(0x40 <= a >> 8 < 0x58 and (a & 31) + w <= 32 for a in lines)
        ok = ok and all(0x40 <= a >> 8 < 0x58 and (a & 31) + 1 <= 32 for a in hatch)
        if ok:
            bands = _bands(lines, w) + _bands(hatch, 1)
            need = sum((b[4] + 1) // 2 for b in bands)
            ok = len(bands) <= NBAND and nspr + need <= NSPR
            if ok:
                nspr += need
        out.append((e, flags, rows, gfx, 'sprite' if ok else 'ula', w, lines, hatch, kind))
    return out


def entry_pixels(R, get, e, fill):
    """Run the game's own code on entry e alone, the whole screen reading `fill`: -> {screen address: byte}."""
    from .simpool import machine
    o = _Ov(get, fill)
    regs = list(R)
    regs[6], regs[7], regs[24] = e >> 8, e & 255, NEXT       # main HL = the entry, at local.draw.next
    s = machine(_rw(), o, regs, 't')
    s.set_tracer(_Ports(ports=[]))
    if not _run(s, DONE, 200000):
        raise RuntimeError('entry %04X never reached local.draw.done' % e)
    return {a: v for a, v in o.ov.items() if hwaddr.SCREEN <= a <= hwaddr.SCREEN_END}


def truth(R, get, entries):
    """The figures as the game draws them, per pixel, in list order: {(x, y): (type, 'ink' | 'black')}. Ink in the
    original's colours, mask holes black as the original shows them (owner 2026-12-19, "do A for navy seals")."""
    out = {}
    for e, flags, rows, gfx, how, w, lines, hatch, kind in entries:
        if how != 'sprite':
            continue
        p0, p1 = entry_pixels(R, get, e, 0x00), entry_pixels(R, get, e, 0xFF)
        hs = set(hatch)
        for a in set(p0) | set(p1):
            v0, v1 = p0.get(a, 0), p1.get(a, 0xFF)
            x, y = _xy(a)
            t = 'shadow' if a in hs else kind
            for k in range(8):
                m = 0x80 >> k
                if not CLIP[0] <= x + k <= CLIP[1] or not CLIP[2] <= y <= CLIP[3]:
                    continue                    # the black margins: hidden in the original, clipped in the build
                if v0 & m:
                    out[(x + k, y)] = (t, 'ink')
                elif not v1 & m:
                    out[(x + k, y)] = (t, 'black')
    return out


DE_ALT = {20, 21}                       # not-address: D', E' in the register list
# the plotter's EXX at an entry (POP HL / POP DE next, DE' written before any read): the body's, and the one just past
# the exit's LD SP,nn / RET (the unmasked entries' start)
DE_WRITERS = (BODY, EXIT + 4)


def ev_draw(patch, get, R, ns, hp, pages, alt, psite, check_pixels=True):
    """One drawer call: the original and the patched machine from plotter.entry to the caller; the scratch pages
    must come back as they were, no pattern a sprite showed may change before the attributes move off it, and the
    call must last at least the original's time from the list (the pace window), less its debt. -> (failures, counts)"""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    fl, cn = [], collections.Counter()
    sp0 = R[12]
    ret = get(sp0) | get(sp0 + 1) << 8
    entries = plan(get)
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    ports = []
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, ret, sp=(sp0 + 2) & 0xFFFF):
        return ['original never returned'], cn
    p = _OvP(get, alt, psite, ns, hp, pages)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    speed = ns.nr.get(7, 0)
    n0 = len(ns.ports)
    ns.clock(sp.registers, (R[25] // T_LINE) % LINES)
    ns.protect, ns.overwritten = ns.shown_patterns(), 0
    debt0 = hp[V_PACE + 4] | hp[V_PACE + 5] << 8
    built = hp[patch.syms['v_bt']]                 # a player build since the last call: its hook time comes off the target
    try:
        reached = _run(sp, ret, sp=(sp0 + 2) & 0xFFFF)
    except Exception as x:                       # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]], cn
    if not reached:
        return ['hook never returned'], cn
    diff = [i for i in CMP if so.registers[i] != sp.registers[i]]
    if diff and set(diff) <= DE_ALT:
        cn["DE' to watch"] = 1          # the replay proves it dead: the next EXX must be the drawer's own
        diff = []
    for i in diff:
        fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    cn['R comparisons'] += 1
    if p.romw:
        fl.append('hook wrote the ROM')
    real = ns.real + (sp.registers[25] - ns.t_last) / (8.0 if ns.nr.get(7, 0) & 3 == 3 else float(1 << (ns.nr.get(7, 0) & 3)))
    ns.R = None
    if (ns.nr[0x50], ns.nr[0x52], ns.nr[0x53]) != (0xFF, GP2, GP3):
        fl.append('slots 0 / 2 / 3 not given back (%02X %02X %02X)' % (ns.nr[0x50], ns.nr[0x52], ns.nr[0x53]))
    for pg, want_pg in ((ZP, scratch_page(0)), (FP, scratch_page(0xFF))):
        if bytes(pages[pg]) != want_pg:
            fl.append('scratch page %d not put back' % pg)
            pages[pg][:] = want_pg
    if ns.overwritten:
        fl.append('a shown pattern changed: %d bytes' % ns.overwritten)
    ns.protect = set()
    tgt = target128(patch.tgt, get) - (patch.syms['BLD128'] if built else 0)
    cn['T target'] = tgt * T_LINE // 128 // (8 if speed & 3 == 3 else 1 << (speed & 3))   # the game's own speed
    cn['T real'] = int(real - (R[25] // T_LINE) % LINES * T_LINE)
    debt = hp[V_PACE + 4] | hp[V_PACE + 5] << 8
    short = cn['T target'] - cn['T real'] - (debt0 - debt) * T_LINE // 16
    if short > 2 * T_LINE:
        fl.append('pace: the call lasted %d T, the original\'s time %d T, debt %d -> %d' % (cn['T real'], cn['T target'], debt0, debt))
    if ns.nr.get(7, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(7, 0)))
    if ports != ns.ports[n0:]:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[n0:][:3]))
    del ns.ports[n0:]
    spr, ula = set(), set()
    for e, flags, rows, gfx, how, w, lines, hatch, kind in entries:
        if how == 'skip':
            continue
        cn['entries as sprites' if how == 'sprite' else 'entries in door-frame mode' if get(MODE) else
           'entries drawn on the ULA (cannot be sprites)'] += 1
        dst = spr if how == 'sprite' else ula
        dst.update(a & 0xFF00 | (a + k) & 0xFF for a in lines for k in range(w))    # not-address: a mask (INC L: a wide entry wraps in its line)
        dst.update(hatch)
    for a in set(o.ov) | set(p.ov):
        vo, vp, pre = o.ov.get(a, get(a)), p.ov.get(a, get(a)), get(a)
        if hwaddr.SCREEN <= a <= hwaddr.SCREEN_END and a in spr:
            if a in ula:
                cn['screen bytes of a sprite and a ULA entry (not compared)'] += 1
                continue
            want = pre
        else:
            want = vo
        if vp != want:
            fl.append('memory %04X: original %02X, before %02X, patched %02X' % (a, vo, pre, vp))
            break
    t_o, t_p = so.registers[25] - R[25], sp.registers[25] - R[25]
    cn['T original'], cn['T patched'] = t_o, t_p
    if check_pixels:
        want = truth(R, get, entries) if not get(MODE) else {}
        got = ns.render()
        if want != got:
            miss = sorted(k for k in want if got.get(k) != want[k])
            more = sorted((k for k in got if k not in want), key=str)
            fl.append('sprite pixels differ: %d wrong or missing %s, %d extra %s' % (len(miss), miss[:3], len(more), more[:3]))
        else:
            cn['sprite pixels compared'] += len(got)
        cn['sprites on show'] = ns.shown()
    return fl, cn


def ev_hide(patch, pc, get, R, ns, hp, pages, alt, psite):
    """local.still.entry / local.maproom.entry / local.player.build / irq.play: original and patched to the instruction
    after the displaced ones (the build hook keeps the frame's key in the hook page; its sprites setting is not checked;
    the interrupt hook switches sprites off only when it came from the box wipe's HALTs)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop = pc + {STILL: 3, MAP: 7, BUILD: 4, IRQ: 0}[pc]   # the map room: after the XOR A that follows the displaced LD BC
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=[]))
    _run(so, stop, 100)
    on = ns.nr.get(0x15, 0)
    p = _OvP(get, alt, psite, ns, hp, pages)
    R2 = list(R)
    if pc == IRQ:                                # entered through the vector: the stub first
        R2[24] = patch.syms['s_vec']
    sp = machine(Sim, p, R2, 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    try:
        if not _run(sp, stop, 200):
            return ['hide hook never reached %04X' % stop]
    except Exception as x:
        return ['hide hook crashed: %s' % str(x)[:80]]
    fl = ['register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i])
          for i in CMP if so.registers[i] != sp.registers[i]]
    free = {(R[12] - k) & 0xFFFF for k in (1, 2, 3, 4)} if pc == IRQ else ()   # the stub's AF / HL, below the return
    for a in set(o.ov) | set(p.ov):
        if a not in free and o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X differs' % a)
            break
    if pc == IRQ:                                # sprites off exactly when the interrupt came from the wipe's HALTs
        ret = get(R[12]) | get((R[12] + 1) & 0xFFFF) << 8
        if ret in (WIPE + 15, WIPE + 16) and get(WIPE + 14) == 0x76:
            if ns.nr.get(0x15, 0) & 1:
                fl.append('sprites left on')
        elif ns.nr.get(0x15, 0) != on:
            fl.append('sprites changed')
    elif pc != BUILD and ns.nr.get(0x15, 0) & 1:
        fl.append('sprites left on')
    if pc == BUILD and ns.nr.get(0x50) != 0xFF:
        fl.append('slot 0 not given back')
    return fl


# ---- the replay ------------------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, pixels_every=1):
    """Replay the RZX on the original; at every drawer call and every hide site the original and the patched machine
    from the same state (registers with R, memory, slots, speed, sprite pixels against the game's own drawing).
    -> (Counter, examples[, states])"""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = alt_rom(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    hooks = {a for a, old, new in patch.sites if a != VECTOR} | {IRQ}
    states = []
    cnt = collections.Counter()
    ratios = []
    pace = []

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.halted = None
            h.watch = None

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            h.ns = NextState()
            h.hp = bytearray(patch.hpage)
            h.pages = new_pages()
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def get(h, a):
            return h.mem[a]

        def before(h, pc):
            if h.watch and h.mem[pc] == 0xD9:
                if pc in DE_WRITERS:
                    c["drawer: DE' different, proven dead (the next EXX the drawer's)"] += 1
                else:
                    h.fail("drawer: DE' different and read (EXX at %04X)" % pc, h.watch)
                h.watch = None
            if pc in hooks:
                cnt[pc] += 1
                if hasattr(h.mem, 'o7ffd') and not h.mem.o7ffd & 0x10:
                    h.fail('a hook reached with ROM 0 paged', (pc,))
                for a, old, new in patch.sites:
                    if (pc == a or (a == VECTOR and pc == IRQ)) and bytes(h.mem[a + k] for k in range(len(old))) != old:
                        h.fail('the game changed a site', (a,))
                if pc == DRAW:
                    c['drawer calls'] += 1
                    if h.R[26]:
                        h.fail('drawer entered with interrupts on')
                    if collect and len(states) < collect and c['drawer calls'] % 53 == 1:
                        states.append((list(h.R), bytes(h.mem[a] for a in range(65536))))
                    fl, cn = ev_draw(patch, h.get, h.R, h.ns, h.hp, h.pages, alt, psite,
                                     check_pixels=c['drawer calls'] % pixels_every == 0)
                    if cn["DE' to watch"]:
                        h.watch = (h.frame,)
                    for k in ('entries as sprites', 'entries in door-frame mode', 'entries drawn on the ULA (cannot be sprites)',
                              'screen bytes of a sprite and a ULA entry (not compared)', 'sprite pixels compared', 'R comparisons'):
                        c[k] += cn[k]
                    c['most sprites on show'] = max(c['most sprites on show'], cn['sprites on show'])
                    if cn['T original'] and not h.mem[MODE]:
                        ratios.append(cn['T patched'] / 8.0 / cn['T original'])
                        pace.append((cn['T real'], cn['T original'], cn['T target']))
                    for k in fl:
                        h.fail('drawer: %s' % k.split(':')[0], (k[:200],))
                elif pc in (STILL, MAP, BUILD, IRQ):
                    if pc == IRQ and h.get(h.R[12]) | h.get((h.R[12] + 1) & 0xFFFF) << 8 in (WIPE + 15, WIPE + 16):
                        c['interrupts in the box wipe'] += 1
                    c[{STILL: 'still pictures', MAP: 'map rooms', BUILD: 'player builds', IRQ: 'interrupts'}[pc]] += 1
                    for k in ev_hide(patch, pc, h.get, h.R, h.ns, h.hp, h.pages, alt, psite):
                        h.fail('%s: %s' % (NAMES[pc], k.split(':')[0]), (k[:200],))
            elif pc in SEQUELS or pc in INTERIORS:
                cnt[pc] += 1
            elif pc in HALTS and h.ns.shown() and h.halted != (pc, h.frame):
                h.halted = (pc, h.frame)                 # a HALT repeats while it waits: once a frame
                c['frames halted at a %s with sprites shown' % HALTS[pc]] += 1

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    for a in INTERIORS:
        if cnt[a] != (cnt[SEQUELS[a]] if a in SEQUELS else 0):
            c['jump into a patched instruction (%04X)!' % a] += 1
    if ratios:
        ratios.sort()
        c['pace: drawer time, median % of the original'] = int(100 * ratios[len(ratios) // 2])
        c['pace: drawer time, highest % of the original'] = int(100 * ratios[-1])
    if pace:
        c['pace: modelled call time, % of the original (all calls)'] = round(100.0 * sum(a for a, b, t in pace) / sum(b for a, b, t in pace), 2)
        c['pace: the list\'s target, % of the original (all calls)'] = round(100.0 * sum(t for a, b, t in pace) / sum(b for a, b, t in pace), 2)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit cases and negative controls -------------------------------------------------------------------------------

def _set_entry(mem, i, flags=None, rows=None, scr=None):
    e = LIST + ESIZE * i
    if flags is not None:
        mem[e] = flags
    if rows is not None:
        mem[e + 1] = rows
    if scr is not None:
        mem[e + 4], mem[e + 5] = scr & 255, scr >> 8


def unit_tests(patch, states, neg=True):
    """Cases the recording may not reach, from its own drawer states: each CPU speed on entry, the door-frame mode,
    an entry with more rows than a sprite takes, an entry at the right edge (its columns wrap), and the hide sites."""
    c = collections.Counter()
    alt = alt_rom(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    for n, (R, mem) in enumerate(states[:6]):
        drawn = [i for i in range(NENTRY) if mem[LIST + ESIZE * i] & 0x81 != 0x01]
        cases = [('speed %d' % s, {}) for s in range(4)] + [('door-frame mode', {'mode': 1})]
        if drawn:
            cases.append(('an entry of %d rows' % (MAXR + 1), {'rows': (drawn[0], MAXR + 1)}))
            wide = [i for i in drawn if entry_lines(mem[LIST + ESIZE * i], 1, hwaddr.SCREEN)[0] > 1]
            if wide:                                    # a one-byte entry fits at column 31: only a wide one wraps
                cases.append(('an entry at column 31', {'col': wide[0]}))
        for name, change in cases:
            m = bytearray(mem)
            if 'mode' in change:
                m[MODE] = change['mode']
            if 'rows' in change:
                _set_entry(m, change['rows'][0], rows=change['rows'][1])
            if 'col' in change:
                e = LIST + ESIZE * change['col']
                scr = m[e + 4] | m[e + 5] << 8
                _set_entry(m, change['col'], scr=(scr & ~31) | 31)
            ns = NextState(speed=n % 4 if not name.startswith('speed') else int(name[-1]))
            ns.nr[0x15] = 1
            for k in range(8):
                ns.attr[k] = [40, 40, 0x30, 0xC0 | k, 0x80]          # shown before: the hook must replace or hide them
            fl, cn = ev_draw(patch, m.__getitem__, R, ns, bytearray(patch.hpage), new_pages(), alt, psite)
            if name == 'door-frame mode' and ns.nr.get(0x15, 0) & 1:
                fl.append('sprites left on in the door-frame mode')
            if name.startswith('an entry') and not (cn['entries drawn on the ULA (cannot be sprites)'] or
                                                    cn['entries in door-frame mode']):
                fl.append('the entry was not left to the ULA')
            c['drawer: %s %s' % (name, 'FAIL!' if fl else 'ok')] += 1
            if fl and c['  example'] < 3:
                c['  example'] += 1
                c['  %s: %s' % (name, fl[:2])] += 1
        for pc in (STILL, MAP, BUILD, IRQ):
            R2 = list(R)
            R2[24] = pc
            R2[26] = 1
            ns = NextState()
            ns.nr[0x15] = 1
            fl = ev_hide(patch, pc, mem.__getitem__, R2, ns, bytearray(patch.hpage), new_pages(), alt, psite)
            k = '%s hook' % NAMES[pc]
            c['%s %s' % (k, 'FAIL!' if fl else 'ok')] += 1
            if fl and c['  example'] < 3:
                c['  example'] += 1
                c['  %s: %s' % (k, fl[:2])] += 1
    return c


def _broken(patch, sym, off, new):
    import copy
    q = copy.copy(patch)
    a = patch.syms[sym] + off
    if a < 0x2000:
        hp = bytearray(patch.hpage)
        hp[a:a + len(new)] = new
        q.hpage = bytes(hp)
    else:
        page = bytearray(patch.page)
        page[a - 0x2000:a - 0x2000 + len(new)] = new
        q.page = bytes(page)
    return q


def negative_patches(patch):
    import copy
    no_next = copy.copy(patch)
    no_next.sites = [s for s in patch.sites if s[0] != NEXT]
    return [('drawer leaves the CPU at 28 MHz', _broken(patch, 'neg_spd', 3, b'\0\0\0')),
            ('sprites one line low', _broken(patch, 'neg_y', 0, b'\xC6\x21')),
            ('ink lost in the pattern', _broken(patch, 'SPREAD', 0x80, b'\0')),
            ('scratch page not put back', _broken(patch, 'neg_rz', 0, b'\0\0')),
            ('the scratch page never mapped for the pass', _broken(patch, 'neg_zp', 0, b'\0\0\0')),
            ('a box wipe with sprites left on', _broken(patch, 'neg_irq', 0, bytes(4))),
            ('interrupt hook R off by one', _broken(patch, 'neg_ia', 1, b'\xC0')),
            ('sprites not clipped to the play area', _broken(patch, 'neg_clip', 0, bytes(20))),
            ('the pass over 0xFF never mapped', _broken(patch, 'neg_conv', -4, b'\0\0\0\0')),
            ('a run of entries not drawn: R off by one', _broken(patch, 'neg_ff', 1, b'\x06')),
            ('a cached image used for another key', _broken(patch, 'neg_hit', 0, b'\x79')),
            ('the player\'s frame not placed at x & 7', _broken(patch, 'neg_ps', 0, b'\0')),
            ('build hook R off by one', _broken(patch, 'neg_br', 1, b'\xF8')),
            ('a slot stamped as shown never', _broken(patch, 'neg_st', 0, b'\0')),
            ('no wait for the original\'s time', _broken(patch, 'neg_wait', 0, b'\0\0\0')),
            ('drawer exit R off by one', _broken(patch, 'neg_r', 1, b'\xFB')),
            ('still hook never sets R', _broken(patch, 'neg_rst', 0, b'\0\0')),
            ('sprites never switched on', _broken(patch, 'neg_on', 3, b'\0')),
            ('figures coloured as the player', _broken(patch, 'neg_pal', 1, b'\x10')),
            ('door-frame mode leaves the sprites on', _broken(patch, 'neg_mode', 0, b'\0\0\0\0')),
            ('still picture leaves the sprites on', _broken(patch, 'neg_still', 0, b'\0\0\0\0')),
            ('map room leaves the sprites on', _broken(patch, 'neg_map', 0, b'\0\0\0\0')),
            ('local.draw.next site not applied', no_next)]


NEG_STOP = 2000         # frames a broken build is replayed: past the first still (34), drawer (930) and map room (1756)


def _neg_one(z80, name, rzx, stop, states):
    patch = dict(negative_patches(Patch()))[name]
    c, ex = verify(patch, rzx, stop=stop)
    keys = sorted(k for k in c if k.endswith('!'))
    u = unit_tests(patch, states[:2])
    keys += sorted(k for k in u if k.endswith('FAIL!'))
    return name, keys


def _replay(z80, rzx, stop, collect):
    return verify(Patch(), rzx, stop=stop, collect=collect)


def auto(a, z80, name, out, say):
    """nexclash.py auto: the plain build and the sprite build, each boot-checked; with --rzx the replay proof of each
    recording, the unit cases and the broken builds."""
    import concurrent.futures
    import hashlib
    import json
    from pathlib import Path
    from . import runchecks
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if not getattr(a, 'publisher', None):
        a.publisher = PUBLISHER
    if not getattr(a, 'title', None):
        a.title = TITLE
    md5 = lambda p: hashlib.md5(Path(p).read_bytes()).hexdigest()
    say('Game      : Navy SEALs (Ocean, 1989, 128K)')
    say('Engine    : navy_seals; every figure of the game\'s drawer as 4-bit hardware sprites made by the game\'s own '
        'drawing code, in the game\'s depth order; player yellow, bullets and shadows white, other figures red; '
        'scenery, HUD and text on the ULA; door-frame mode, stills and the map room: sprites off')
    ok = True
    plain = out / (name + '.nex')
    z80tonex.convert(str(z80), str(plain), quiet=True, patch=Plain(z80), keep_printer_buffer=True)
    bad = boot_check(plain, z80, None)
    ok = ok and not bad
    say('Plain     : %s  %s  boot %s' % (plain.name, md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    nex = out / (name + '_sprites.nex')
    patch, _ = build(z80, nex)
    bad = boot_check(nex, z80, patch)
    ok = ok and not bad
    say('Sprites   : %s  %s' % (nex.name, md5(nex)))
    say('Boot      : %s' % ('simulated, OK (registers with R, all RAM, both alt ROM images; converter loader and NEXLOAD)'
                            if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    (out / (name + '_outputs.json')).write_text(json.dumps(dict(default=nex.name, plain=plain.name, colours={}), indent=1))
    rzxs = list(getattr(a, 'rzx', None) or [])
    if not rzxs:
        say('Replay    : none in this run (a rebuild: the record\'s verification is the proof); boot evidence only')
        say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
        return bool(ok)
    quick = getattr(a, 'quick', None)
    states = []
    for path in rzxs:
        c, ex, got = verify(Patch(z80), path, stop=quick, collect=8)
        states += got
        fail = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fail and bool(c['entries as sprites']) and bool(c['sprite pixels compared'])
        say('Verify    : %s %d frames%s: %d drawer calls (%d entries as sprites, %d in door-frame mode, %d left on the '
            'ULA), %d stills, %d map rooms, %d R comparisons, %d sprite pixels against the game\'s own drawing: %s'
            % (Path(path).name, c['frames'], ' (stop %d)' % quick if quick else '', c['drawer calls'], c['entries as sprites'],
               c['entries in door-frame mode'], c['entries drawn on the ULA (cannot be sprites)'], c['still pictures'],
               c['map rooms'], c['R comparisons'], c['sprite pixels compared'], 'IDENTICAL' if not fail else 'FAILED %s' % fail))
        say('            most sprites on show %d; pace: the drawer takes %d%% of the original\'s time (median), %d%% at most'
            % (c['most sprites on show'], c['pace: drawer time, median % of the original'],
               c['pace: drawer time, highest % of the original']))
        for k, v in sorted(c.items()):
            if k.startswith('frames halted') or 'not compared' in k:
                say('            %s: %d' % (k, v))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:400]))
    counts = unit_tests(patch, states)
    fail = {k: v for k, v in counts.items() if k.endswith('!')}
    ok = ok and not fail and len(counts) > 2
    say('Unit      : %s: %s' % ('PASSED' if not fail else 'FAILED', dict(counts)))
    names = [n for n, _ in negative_patches(patch)]
    stop = min(x for x in (quick, NEG_STOP) if x)
    with concurrent.futures.ProcessPoolExecutor(min(len(names), os.cpu_count() or 1)) as pool:
        neg = list(pool.map(_neg_one, [z80] * len(names), names, [rzxs[0]] * len(names), [stop] * len(names),
                            [states] * len(names)))
    missed = [n for n, keys in neg if not keys]
    runchecks.negatives(runchecks.RUN, {n: bool(keys) for n, keys in neg})
    ok = ok and not missed
    say('Negatives : %d of %d broken builds caught (%s, %d frames, then the unit cases)%s' % (
        len(neg) - len(missed), len(neg), Path(rzxs[0]).name, stop, '; MISSED %s' % missed if missed else ''))
    for n, keys in neg:
        say('            %s: %s' % (n, ', '.join(keys)[:150] or 'NOT CAUGHT'))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return bool(ok)


def main(argv):
    """python -m nexclash.navy_seals RZX [STOP]: the differential test alone (development)."""
    c, ex = verify(Patch(), argv[1], stop=int(argv[2]) if len(argv) > 2 else None,
                   progress=lambda n, c: print('  frame', n, dict(c), flush=True) if n % 1000 == 0 else None)
    for k, v in sorted(c.items()):
        print('  %-50s %s' % (k, v))
    for k, v in ex.items():
        print('  %s: %s' % (k, v[:2]))
    return 1 if any(k.endswith('!') for k in c) else 0


if __name__ == '__main__':
    import sys
    raise SystemExit(main(sys.argv))
