"""Antiquity Jones (128K, one-man BASIC + machine code game) - engine 'antiquity_jones': the figures as hardware sprites over the game's
own pixels (overlay). Facts and decisions: games/antiquity_jones.md; hooks: asm/antiquity_jones_hooks.asm; places:
docs/sites/antiquity_jones.json.

One XOR plotter draws every figure (16 x 16, one bit a pixel, 3 bytes a row, no attributes) for 12 figure records. The pass over the
records calls it three ways (erase, draw, erase+draw in one loop); a spawn routine calls it a fourth way. The four CALL sites are
wrapped: a record owns two sprites, the new appearance is shown in the idle one before the plot, the old one is hidden after it.
The room draw, the start clear and the exit to BASIC hide everything. The game does not read figure pixels, and the ULA stays the
game's own byte for byte. The game is genuinely 128K (ROM 0 / ROM 1 swaps through its trampoline at 0x5B00, AY, the 128K ROM 1's
interrupt code), so the verify and the boot check here are this engine's own 128K ones (the toolkit's are 48K). Both builds bring both of the 128K's ROMs
(tailplace.bring_rom128): the machine code works from a BASIC program, and NextZXOS has other programs in those ROMs.
"""
import collections
import hashlib
import os

from . import hwaddr, sitetable
from .detectors import is_antiquity_jones      # noqa: F401  (the registry's detector)

from . import hooklib
CMP = hooklib.CMP                                      # all but T, MEMPTR (and R): hooks do not preserve R

T = sitetable.load('antiquity_jones')
S = T.site
CALLS = {   # site -> (hook symbol, what the CALL calls, kind)
    S('local.plot.call_pair'): ('h_pair', S('local.plot.pair_entry'), 'pair'),
    S('local.plot.call_draw'): ('h_draw', S('local.plot.draw_entry'), 'draw'),
    S('local.plot.call_erase'): ('h_erase', S('local.plot.erase_entry'), 'erase'),
    S('local.plot.call_spawn'): ('h_spawn', S('local.plot.erase_entry'), 'spawn'),
    S('local.room.draw_call'): ('h_room', S('local.room.draw'), 'room'),
    S('local.start.clear_call'): ('h_start', S('screen.clear'), 'start'),
}
EXIT_JP = S('local.exit.return_to_basic') + 4          # the LD BC,nn that becomes JP h_exit
EXIT_RET = S('local.exit.return_to_basic') + 7
FIGS = S('figure.table')
NREC, RECLEN = 12, 15                                  # not-address: figure records and their size
SCRATCH = S('scratch.area')
V_PAR = SCRATCH + 0x1000                               # not-address: the asm's parity bytes (V_PAR)
TAIL_ADDR = SCRATCH + 0x1800                           # not-address: the start-up tail, apart from hooks and state
ROM_PAGE = 24                      # not-address: the pages with the 128K's ROM 1 (ROM_PAGE: its upper half, the start-up's registers in it)
START_PC = 0xFFF4                  # not-address: the snapshot's PC 0xFFFF is a JR whose target is here (JP the IM 2 handler)
UNPACKED_PC = START_PC             # the first run of the game's own code in a recording: the IM 2 entry (the BASIC loader before it is not the build's)
PAT_BYTES = 128                                        # not-address: one 16 x 16 4-bit pattern
# one colour per figure type (palette entry 1 of block `type`): RGB332, as asm/antiquity_jones_hooks.asm's setup writes them
COLOURS = {0: (0xFC, 'bright yellow (type 0, the player: images 0-5)'), 1: (0xE0, 'bright red (type 1: image 7)'),
           2: (0xE3, 'bright magenta (type 2: images 8, 9)'), 3: (0xFF, 'white (type 3: image 10)'),
           4: (0xF0, 'orange (type 4: image 12)'), 5: (0x1C, 'bright green (type 5: image 13)'),
           6: (0xF6, 'pink (type 6: images 1, 14)'), 7: (0xDF, 'pale green-white (type 7: images 6, 11)')}
SWAP = S('local.record.swap')
STATE = 2 * NREC                                       # not-address: V_PAR (12 parities) then V_MAP (12 pair ids)


def load_profile():
    from . import enginekit
    return enginekit.load_profile('antiquity_jones')


def patterns(snap):
    """The sprite patterns, one a frame number: the 32 bytes of the shift-0 picture (2 bytes a row, 16 rows), each bit an ink index 1
    nibble. Read from the snapshot through the game's own image table. -> bytes (frames * 128)."""
    gfx = sitetable.read(snap, S('local.gfx.base_var'), 4)
    table, base = gfx[0] | gfx[1] << 8, gfx[2] | gfx[3] << 8
    img = sitetable.read(snap, table, 30)
    frames = max(img[2 * i] + img[2 * i + 1] for i in range(15))
    out = bytearray()
    for f in range(frames):
        raw = sitetable.read(snap, base + f * PAT_BYTES, 32)
        for row in range(16):
            for byte in raw[row * 2:row * 2 + 2]:
                for k in range(0, 8, 2):
                    out.append((0x10 if byte >> (7 - k) & 1 else 0) | (1 if byte >> (6 - k) & 1 else 0))
    return bytes(out)


class Patch:
    name = 'Antiquity Jones figures -> hardware sprites over the game\'s own pixels (RAM hole hooks; the 128K\'s own two ROMs)'

    def __init__(self, prof=None, hooks=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.hooks = bytes.fromhex(h['hooks']) if hooks is None else hooks
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.hook_page_data = b''
        self.extra_banks = {}
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True              # the 128K ROM trampoline at 0x5B00 is read before it is written
        self.tail_addr = TAIL_ADDR
        self.max_tail = 0x400
        from .tailplace import bring_rom128
        bring_rom128(self, ROM_PAGE)
        self.sites = []
        self.start_pc = START_PC
        self.omit = set()                            # site kinds left unpatched (the negative controls)

    def new_sites(self):
        """[(address, new bytes)] of every patched site (no snapshot needed)."""
        out = [(a, bytes([0xCD]) + self.syms[sym].to_bytes(2, 'little')) for a, (sym, _t, kind) in CALLS.items() if kind not in self.omit]
        if 'swap' not in self.omit:
            out.append((SWAP, bytes([0xC3]) + self.syms['h_swap'].to_bytes(2, 'little')))
        if 'exit' not in self.omit:
            out.append((EXIT_JP, bytes([0xC3]) + self.syms['h_exit'].to_bytes(2, 'little')))
        return out

    def psite(self):
        """{address: byte} of the patched game's code: the sites and the hooks."""
        d = {a + k: v for a, new in self.new_sites() for k, v in enumerate(new)}
        d.update({SCRATCH + k: v for k, v in enumerate(self.hooks)})
        return d

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('Antiquity Jones patch expects the 128K snapshot')
        if not is_antiquity_jones(snap):
            raise ValueError('Not the supported Antiquity Jones snapshot')
        end = SCRATCH + len(self.hooks)
        if any(sitetable.read(snap, SCRATCH, 0x2000)):
            raise ValueError('the hook hole 0x%04X is not empty in this snapshot' % SCRATCH)
        sites = [(a, sitetable.read(snap, a, 3), new) for a, new in self.new_sites()]
        self.sites = sites
        ram = bytearray(snap.banks[5] + snap.banks[2])          # 0x4000-0xBFFF
        for a, old, new in sites:
            ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + 3] = new
        ram[SCRATCH - hwaddr.SCREEN:end - hwaddr.SCREEN] = self.hooks
        ram[V_PAR - hwaddr.SCREEN:V_PAR - hwaddr.SCREEN + STATE] = bytes(NREC) + bytes(range(NREC))
        snap.banks[5], snap.banks[2] = bytes(ram[:0x4000]), bytes(ram[0x4000:])   # not-address: bank size
        self.hook_page_data = patterns(snap)
        if len(self.hook_page_data) > 0x2000:
            raise ValueError('patterns do not fit the stub bank page')
        snap.pc = self.start_pc
        self.snap_pc_ok = bytes(snap.banks[0][0x3FF4:0x3FF7]) == b'\xc3\xee\x86'


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True, keep_printer_buffer=True)     # the record's plain_rom: the 128K's ROMs
    bad = boot_check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = boot_check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s  (tail 0x%04X)' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200], conv[1]))
    return not bad and not bad2, patch


def boot_check(nex, z80, patch=None, tail=None):
    """Boot the NEX in the Next model (nextboot.boot) to the start PC: registers, the NEX banks = the (patched) snapshot's (the
    patterns ride in the stub bank, not in a game bank), RAM view, MMU, paging (7FFD = the snapshot's, ROM 1), both of the
    128K's ROMs as the alternate ROM ($8C = 0x80), sprites enabled with the palette and the patterns the Next shows."""
    import copy
    from . import nextboot, z80tonex as zt
    s = zt.Z80Snapshot(z80)
    if patch is not None:
        patch = copy.deepcopy(patch)
        patch.apply(s)
    st = nextboot.boot(nex, s.pc, nexload=patch is not None)
    R, mem = st['R'], st['mem']
    bad = [b for b in st['bad'] if not b[0].startswith('read of ROM')]
    w = lambda h, lo: R[h] * 256 + R[lo]
    got = [w(2, 3), w(4, 5), w(6, 7), w(0, 1), w(8, 9), w(10, 11), w(18, 19), w(20, 21), w(22, 23),
           w(16, 17), R[12], R[14], R[27], R[26]]
    exp = [s.bc, s.de, s.hl, s.a * 256 + s.f, s.ix, s.iy, s.bc_, s.de_, s.hl_, s.a_ * 256 + s.f_,
           s.sp, s.i, s.im, s.iff1]
    bad += [('register', i, g, e) for i, (g, e) in enumerate(zip(got, exp)) if g != e]
    banks, _, _ = nextboot.load_nex(nex)
    for b in range(8):
        if bytes(banks[b]) != bytes(s.banks[b]):
            bad.append(('NEX bank differs from the (patched) snapshot', b))
    top = s.port7ffd & 7
    ram = s.banks[5] + s.banks[2] + s.banks[top]
    t0, t1 = tail if tail else (TAIL_ADDR, TAIL_ADDR + 0x100)
    diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN] and not t0 <= a < t1]
    if diffs:
        bad.append(('RAM differs', len(diffs), diffs[:6]))
    if st['p7ffd'] != s.port7ffd or st['p1ffd'] != (4 if s.port7ffd & 0x10 else 0):    # ROM 1 = the Next's ROM 3 (1FFD bit 2)
        bad.append(('paging', hex(st['p7ffd']), hex(s.port7ffd), hex(st['p1ffd'])))
    if st['mmu'] != [0xFF, 0xFF, 10, 11, 4, 5, 2 * top, 2 * top + 1]:
        bad.append(('MMU', st['mmu']))
    if st['nr'].get(0x8C, 0) != 0x80:
        bad.append(('$8C', st['nr'].get(0x8C)))
    from skoolkit import ROM128, read_bin_file
    for k in (0, 1):
        own, regs = read_bin_file(ROM128[k], 16384), range(0x3CA0, 0x3CB4) if k else ()          # not-address: the start-up's registers in ROM 1
        off = [a for a in range(16384) if st['alt'][k][a] != own[a] and a not in regs]
        if off:
            bad.append(('alternate ROM image %d is not the 128K\'s ROM %d' % (k, k), len(off), off[:4]))
    if patch is not None:
        if (0x15, 0x01) not in st['nrlog']:
            bad.append(('sprites not enabled',))
        if not getattr(patch, 'snap_pc_ok', False):
            bad.append(('start PC 0x%04X is not JP IM 2 handler' % START_PC,))
    return bad


# ---------------------------------------------------------------------------------------------
# The Next's side: sprite attributes, patterns, palette
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self):
        self.nr = {}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)           # the sprite pattern memory is 16K
        self.patp = 0
        self.cur = 0
        self.pal = [0] * 256
        self.pali = 0
        self.par = bytearray(NREC) + bytearray(range(NREC))   # the hooks' RAM state (V_PAR, V_MAP), kept here between events

    def copy(self):
        n = NextState.__new__(NextState)
        n.nr, n.attr, n.pat, n.patp, n.cur = dict(self.nr), [list(a) for a in self.attr], bytearray(self.pat), self.patp, self.cur
        n.pal, n.pali, n.par = list(self.pal), self.pali, bytearray(self.par)
        return n

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if reg == 0x34:
            self.cur = val & 0x7F
        elif 0x35 <= reg <= 0x39:
            self.attr[self.cur][reg - 0x35] = val
        elif reg == 0x40:
            self.pali = val
        elif reg == 0x41:
            self.pal[self.pali] = val
            if not self.nr.get(0x43, 0) & 0x80:
                self.pali = (self.pali + 1) & 255

    def port(self, port, val):
        if port & 0xFF == 0x5B:                          # not-address: the sprite pattern port
            self.pat[self.patp % hwaddr.BANK_SIZE] = val
            self.patp += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80)

    def pixels(self, i, out=None):
        """{(x, y): RGB332} of a visible 4-bit sprite in ULA coordinates, inside the 256 x 192 screen (the sprite clip window)."""
        out = {} if out is None else out
        a0, a1, a2, a3, a4 = self.attr[i]
        if not a3 & 0x80:
            return out
        if not (a3 & 0x40 and a4 & 0x80):
            out['not a 4-bit sprite'] = 1
            return out
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            p = base + j * 8
            for k in range(8):
                b = self.pat[p + k]
                for xx, v in ((x + 2 * k, b >> 4), (x + 2 * k + 1, b & 15)):
                    if v and 0 <= xx < 256 and 0 <= y + j < 192:
                        out[(xx, y + j)] = self.pal[(a2 & 0xF0) | v]
        return out

    def record(self, r):
        """The two sprites of record r drawn in order (the higher sprite is in front): {(x, y): colour}."""
        out = {}
        for i in (2 * r, 2 * r + 1):
            self.pixels(i, out)
        return out

    def n_visible(self):
        return sum(1 for i in range(128) if self.visible(i))


def screen_xy(a):
    return ((a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38))


def ink_of(ov):
    """{(x, y)} lit by the writes in ov (a plot on a screen that read 0)."""
    out = set()
    for a, m in ov.items():
        if hwaddr.SCREEN <= a <= hwaddr.SCREEN_END:
            x, y = screen_xy(a)
            for k in range(8):
                if m >> (7 - k) & 1:
                    out.add((x + k, y))
    return out


# ---------------------------------------------------------------------------------------------
# One event: original and patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------

class _O:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get, self.ov = get, {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.SCREEN:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _Zero(_O):
    """The game's own memory with the screen reading 0 (the truth run)."""

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if hwaddr.SCREEN <= a <= hwaddr.ATTR_END:
            return 0
        return self.get(a)


class _P(_O):
    """The patched game: the sites and the hooks over the live memory, the hooks' state in ns.par."""

    def __init__(self, get, psite, ns):
        _O.__init__(self, get)
        self.psite, self.ns = psite, ns

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        if v is not None:
            return v
        if V_PAR <= a < V_PAR + STATE:
            return self.ns.par[a - V_PAR]
        return self.get(a)

    def __setitem__(self, a, v):
        if V_PAR <= a < V_PAR + STATE:
            self.ns.par[a - V_PAR] = v
        elif a >= hwaddr.SCREEN:
            self.ov[a] = v


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _machine(Sim, mem, regs, ns, slot):
    from .simpool import machine
    from . import z80n
    sim = machine(Sim, mem, regs, slot)

    class Tr:
        def read_port(self, regs_, port):
            return 0xFF

        def write_port(self, regs_, port, value, *x):
            if ns is not None:
                ns.port(port, value)
    sim.set_tracer(Tr())
    z80n.install(sim, ns.nextreg if ns is not None else None)
    return sim


def _run(sim, stop, limit=300000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


KIND = {a: k for a, (_s, _t, k) in CALLS.items()}
KIND[EXIT_JP] = 'exit'
KIND[SWAP] = 'swap'
STOP = {a: (a + 3) for a in CALLS}
STOP[S('local.room.draw_call')] = S('local.room.draw')
STOP[S('local.start.clear_call')] = S('screen.clear')
STOP[EXIT_JP] = EXIT_RET
STOP[SWAP] = SWAP + 3
PLOT_KINDS = ('pair', 'draw', 'erase', 'spawn')
DEAD = 64                                              # not-address: stack bytes below SP a hook may leave different


def _cmp():
    from . import hooklib
    return hooklib.CMP


def colour_of(t):
    return COLOURS[t][0]


def ink(Sim, get, R, entry, ret):
    """The pixels the game's OWN plot routine `entry` sets for the record in IX, run on a screen that reads 0."""
    z = _Zero(get)
    sz = _machine(Sim, z, list(R), None, 'z')
    sz.registers[12] = (R[12] - 2) & 0xFFFF
    z[sz.registers[12]] = ret & 255
    z[sz.registers[12] + 1] = ret >> 8
    sz.registers[24] = entry
    ok = _run(sz, ret, 20000)   # not-address: step budget
    return ink_of(z.ov) if ok else None


def setup_machine(patch, get, R, Sim):
    """The loader stub's setup routine run on the Next model -> NextState (palette, patterns, sprites off, sprites on)."""
    ns = NextState()
    img = {}
    for k, v in enumerate(patch.stub_extra):
        img[0xD000 + k] = v   # not-address: stub page address in the setup image
    for k, v in enumerate(patch.hook_page_data):
        img[0xE000 + k] = v   # not-address: stub page address in the setup image
    m = _O(lambda a: img.get(a, 0))
    m.ov = dict(img)                                    # the stub bank is above the game's write line
    regs = list(R)
    sim = _machine(Sim, m, regs, ns, 'u')
    r = sim.registers
    r[12], r[24] = 0xFF00, patch.setup_call   # not-address: register value
    m.ov[0xFEFE], m.ov[0xFEFF] = 0, 0   # not-address: IM 2 vector bytes
    r[12] = 0xFEFE   # not-address: register value
    if not _run(sim, 0, 200000):
        raise ValueError('the setup routine did not return')
    return ns


def ixof(R):
    from skoolkit import simutils as u
    return R[u.IXh] << 8 | R[u.IXl]


def event(patch, pc, get, R, ns, psite, Sim, st, M=None):
    """Original and hook from one state (get = memory reader, R = registers, ns = the Next state, changed by the hook).
    -> failure strings."""
    fails = []
    kind, stop = KIND[pc], STOP[pc]
    o = _O(get)
    so = _machine(Sim, o, list(R), None, 'o')
    so.registers[24] = pc
    if not _run(so, stop, 200000):
        fails.append('original did not reach its exit')
    changed = set()
    for a, v in o.ov.items():
        if hwaddr.SCREEN <= a <= hwaddr.SCREEN_END and v != get(a):
            x, y = screen_xy(a)
            changed |= {(x + k, y) for k in range(8) if (v ^ get(a)) >> (7 - k) & 1}
        elif hwaddr.ATTR <= a <= hwaddr.ATTR_END and kind in PLOT_KINDS:
            st['figure attribute writes'] += 1
            fails.append(('a plot wrote an attribute: clash not removed', a))
    st['figure pixels changed by the game\'s plots'] += len(changed)
    p = _P(get, psite, ns)
    sp = _machine(Sim, p, list(R), ns, 'p')
    sp.registers[24] = pc
    before = ns.copy()
    rec = None
    if kind in PLOT_KINDS:
        ix_ = ixof(sp.registers)
        rec = (ix_ - FIGS) // RECLEN
        pair_id = ns.par[NREC + rec] if 0 <= rec < NREC else None
        if not 0 <= rec < NREC or (ix_ - FIGS) % RECLEN:
            fails.append(('IX is not a record', hex(ix_)))
            rec = None
    entry = CALLS[pc][1] if kind in PLOT_KINDS else None
    ixv = ixof(sp.registers)
    typ_old, typ_new = get(ixv), get(ixv + 5)
    if kind in PLOT_KINDS and rec is not None:
        rec = pair_id
        ret = stop
        ink_old = ink(Sim, get, R, S('local.plot.erase_entry'), ret) if kind in ('pair', 'erase', 'spawn') else None
        ink_new = ink(Sim, get, R, S('local.plot.draw_entry'), ret) if kind in ('pair', 'draw') else None
        if kind == 'spawn':
            ink_new = ink_old                           # the spawn draws at the current fields
            typ_new = typ_old
        if (kind in ('pair', 'erase', 'spawn') and ink_old is None) or (kind in ('pair', 'draw') and ink_new is None):
            fails.append('truth run did not finish')
            ink_old = ink_old or set()
            ink_new = ink_new or set()
        # plot entry: the sprites must cover everything the plot touches
        if not _run(sp, entry, 300000):
            fails.append('hook did not reach the plot')
        vis = ns.record(rec)
        miss = [q for q in changed if q not in vis]
        if miss:
            fails.append(('a pixel the plot changes is not under a sprite', miss[:3]))
        st['pixels checked under sprites'] += len(changed)
        need = []
        if kind in ('pair', 'erase'):
            need += [(q, typ_old) for q in (ink_old or ())]
        if kind in ('pair', 'draw', 'spawn'):
            need += [(q, typ_new) for q in (ink_new or ())]
        if kind == 'pair' and ink_old is not None and ink_new is not None:
            both = ink_old & ink_new
        else:
            both = set()
        for q, t in need:
            c = vis.get(q)
            if c is None:
                fails.append(('uncovered at the plot entry', q, t, rec, [get(ixv + k) for k in range(10)], [list(ns.attr[2 * rec]), list(ns.attr[2 * rec + 1])], ns.par[rec]))
                break
            if q in both:
                if c not in (colour_of(typ_old), colour_of(typ_new)):
                    fails.append(('wrong colour at the plot entry', q, hex(c)))
                    break
            elif c != colour_of(t):
                fails.append(('wrong colour at the plot entry', q, hex(c), t))
                break
    if not _run(sp, stop, 300000):
        fails.append('hook did not reach its exit')
    dt = sp.registers[25] - R[25]
    ot = so.registers[25] - R[25]
    st['hook T'] += dt - ot
    if dt - ot > st['most hook T in one event']:
        st['most hook T in one event'] = dt - ot
    bad = [k for k in _cmp() if k != 24 and so.registers[k] != sp.registers[k]]
    if bad:
        fails.append(('registers', bad[:6]))
    if so.registers[24] != sp.registers[24]:
        fails.append('different exit PC')
    low = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        if low - DEAD <= a < low:
            continue
        if V_PAR <= a < V_PAR + STATE:
            continue
        if SCRATCH <= a < SCRATCH + 0x2000 and a not in o.ov:
            fails.append(('hook wrote outside its state', a))
            break
        if o[a] != p[a] and a not in psite:
            fails.append(('memory', a, o[a], p[a]))
            break
    if kind in PLOT_KINDS and rec is not None:
        after = ns.record(rec)
        want = {q: colour_of(typ_new) for q in (ink_new or ())} if kind != 'erase' else {}
        if after != want:
            miss = [q for q in want if after.get(q) != want[q]][:3]
            extra = [q for q in after if q not in want][:3]
            fails.append(('sprites after the plot', 'missing/wrong', miss, 'extra', extra))
        for i in range(24):
            if i // 2 != rec and ns.attr[i] != before.attr[i]:
                fails.append(('another record\'s sprite changed', i))
                break
        if kind != 'erase':
            if sum(ns.visible(2 * rec + j) for j in (0, 1)) != 1:
                fails.append('not exactly one live sprite')
        elif ns.visible(2 * rec) or ns.visible(2 * rec + 1):
            fails.append('sprite left after the erase')
    elif kind == 'swap':
        ixv_ = ixof(sp.registers)
        r = (ixv_ - FIGS) // RECLEN
        want = bytearray(before.par)
        want[NREC + r], want[NREC + r + 1] = want[NREC + r + 1], want[NREC + r]
        if ns.par != want:
            fails.append(('the map after the swap', list(ns.par[NREC:])))
        if ns.attr != before.attr:
            fails.append('a swap changed a sprite')
    else:
        if any(ns.visible(i) for i in range(128)) or ns.par != bytearray(NREC) + bytearray(range(NREC)):
            fails.append('%s leaves sprites on' % kind)
    return fails




class _Mem:
    """What patterns() reads: a .memory with 64K slicing."""

    def __init__(self, m):
        self.memory = m


class _Stop(Exception):
    pass



class View:
    """The rzxplay simulator's paged memory, with slices."""

    def __init__(self, m):
        self.m = m
        self.slots = m.memory

    def __getitem__(self, a):
        if isinstance(a, slice):
            out = bytearray()
            p, stop = a.start, a.stop
            while p < stop:
                n = min(stop, (p | 0x3FFF) + 1)
                out += bytes(self.slots[p >> 14][p & 0x3FFF:(p & 0x3FFF) + n - p])
                p = n
            return bytes(out)
        return self.slots[a >> 14][a & 0x3FFF]

    def __setitem__(self, a, v):
        self.m[a] = v


def verify(patch, rzx_path, stop=None, collect=0, progress=None, first_fail=False):
    """Replay the recording on the ORIGINAL game; at each hook site run the original and the patched code from the same state to the
    common resume point (registers, memory, sprites against the game's own plot routine run on a screen that reads 0). Every
    frame.wait the sprites are checked against the figure table. -> (Counter, examples[, states])."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    Sim = _rw()
    states = []
    psite = patch.psite()
    box = {'ns': None}
    wait = S('frame.wait')
    pcs = set(KIND) | {wait}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((c['events'],) + tuple(info))
        if first_fail:
            raise _Stop()

    def on_pc(pc, sim):
        R, M = sim.registers, View(sim.memory)
        if box['ns'] is None:
            patch.hook_page_data = patterns(_Mem(M))
            box['ns'] = setup_machine(patch, M.__getitem__, list(R), Sim)
            ns = box['ns']
            if bytes(ns.pat[:len(patch.hook_page_data)]) != patch.hook_page_data:
                fail('setup patterns')
            if ns.nr.get(0x15) != 1 or ns.n_visible():
                fail('setup state', (ns.nr.get(0x15), ns.n_visible()))
            for t, (col, _n) in COLOURS.items():
                if ns.pal[t * 16 + 1] != col:
                    fail('setup palette', (t, ns.pal[t * 16 + 1]))
        ns = box['ns']
        if pc == wait:
            if ns.par is None:
                return
            c['wait checks'] += 1
            for r in range(NREC):
                b = FIGS + RECLEN * r
                alive = M[b] != 255 and M[b + 3] < 177
                q = ns.par[NREC + r]
                v = [ns.visible(2 * q), ns.visible(2 * q + 1)]
                if sum(v) != (1 if alive else 0) or (alive and not v[ns.par[q]]):
                    fail('sprites against the figure table', (r, alive, v, ns.par[q]))
                    break
            return
        kind = KIND[pc]
        c['events'] += 1
        c[kind] += 1
        if collect and c['collected ' + kind] < collect:
            c['collected ' + kind] += 1
            states.append((kind, pc, list(R), bytes(M[0:65536]), ns.copy()))
        fl = event(patch, pc, M.__getitem__, list(R), ns, psite, Sim, c)
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())
        if kind in PLOT_KINDS:
            c['most sprites'] = max(c['most sprites'], ns.n_visible())

    try:
        fc, err = RZ.trace(rzx_path, pcs, on_pc, stop=stop)
    except _Stop:
        fc, err = c['events'], None
    if err:
        c['replay stopped: %s!' % err] += 1
    c['frames'] = fc
    for k in ('pair', 'draw', 'erase', 'swap', 'room', 'start', 'exit'):
        c['site ' + k] = c[k]
    if not first_fail and fc > 3000 and not (c['pair'] and c['room'] and c['start']):
        c['a hook never ran!'] += 1
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Cases the recording does not reach, and the negative controls
# ---------------------------------------------------------------------------------------------

def _case(patch, state, pc, mods=None, ns=None, ix=None, psite=None):
    """One event on a collected state with changed bytes / sprite state / IX. -> failure list."""
    from skoolkit import simutils as u
    kind, _pc, R, mem, ns0 = state
    mem = bytearray(mem)
    for a, v in (mods or {}).items():
        mem[a] = v
    R = list(R)
    if ix is not None:
        R[u.IXh], R[u.IXl] = ix >> 8, ix & 255
    n = ns if ns is not None else ns0.copy()
    c = collections.Counter()
    fl = event(patch, pc, mem.__getitem__, R, n, psite or patch.psite(), _rw(), c)
    return fl, n, mem, R


def _pick(states, kind):
    return [s for s in states if s[0] == kind]


def unit_tests(patch, states, neg=True):
    """-> Counter; failure keys end in '!'. Cases: every frame at four shifts and edge X / Y (the plotter as the truth); spawn (the
    call site the recording never reaches); all 12 records live; parity over draw, pair, erase, draw; the hide-all sites with sprites
    up; the sort swap at both ends; the plot sites' clash facts."""
    c = collections.Counter()
    psite = patch.psite()
    pairs, draws = _pick(states, 'pair'), _pick(states, 'draw')
    if not pairs or not draws:
        c['no collected states!'] += 1
        return c

    def check(name, fl):
        c[name] += 1
        if fl:
            c[name + '!'] += 1
            if not c.get('first ' + name):
                c['first ' + name] = str(fl[0])[:200]
    base = pairs[-1]
    ix = ixof(base[2])
    tab = _image_table(base[3])
    # 1. every frame, shifts (X mod 8 = 0, 2, 4, 6 and an odd X), top and bottom Y, near the right edge
    for img, (_first, count) in enumerate(tab):
        for frame in range(count):
            for x, y in ((10, 30), (11, 176), (37, 100), (238, 0)):
                fl, *_ = _case(patch, base, S('local.plot.call_pair'), {ix + 6: img, ix + 7: frame, ix + 8: y, ix + 9: x}, psite=psite)
                check('frame sweep', fl)
    # 2. spawn: the plot at the current fields of a free record
    sp = draws[-1]
    n = sp[4].copy()
    sixx = ixof(sp[2])
    q = n.par[NREC + (sixx - FIGS) // RECLEN]
    n.attr[2 * q][3] = n.attr[2 * q + 1][3] = 0
    for typ, img, fr, y, x in ((3, 10, 0, 100, 100), (0, 2, 3, 40, 230), (7, 6, 1, 176, 10)):
        mods = {sixx + 0: typ, sixx + 1: img, sixx + 2: fr, sixx + 3: y, sixx + 4: x}
        fl, *_ = _case(patch, sp, S('local.plot.call_spawn'), mods, ns=n.copy(), psite=psite)
        check('spawn', fl)
    # 3. all 12 records live, then parity over draw, pair, pair, erase, draw
    ns = sp[4].copy()
    for i in range(128):
        ns.attr[i][3] = 0
    ns.par = bytearray(NREC) + bytearray(range(NREC))
    mem = bytearray(sp[3])
    state = (sp[0], sp[1], sp[2], bytes(mem), ns)
    for r in range(NREC):
        b = FIGS + r * RECLEN
        mods = {b: 255, b + 3: 200, b + 5: r % 8, b + 6: 7, b + 7: 0, b + 8: 40 + 10 * r, b + 9: 20 + 18 * r}
        fl, ns, mem, _ = _case(patch, state, S('local.plot.call_draw'), mods, ns=ns, ix=b, psite=psite)
        state = (sp[0], sp[1], sp[2], bytes(mem), ns)
        check('twelve records', fl)
    c['all twelve live'] = int(all(ns.visible(2 * r) or ns.visible(2 * r + 1) for r in range(NREC)))
    if ns.n_visible() != NREC:
        c['all twelve live!'] += 1
    b = FIGS + 5 * RECLEN
    seq = [('pair', {b + 8: 60, b + 9: 90}), ('pair', {b + 8: 62, b + 9: 92}), ('erase', {b + 5: 255, b + 8: 200}), ('draw', {b + 5: 3, b + 6: 8, b + 7: 1, b + 8: 80, b + 9: 70})]
    for k, mods in seq:
        site = {'pair': S('local.plot.call_pair'), 'erase': S('local.plot.call_erase'), 'draw': S('local.plot.call_draw')}[k]
        m2 = dict(mods)
        if k == 'pair':                                  # the pass has copied new over old before the next call
            m2.update({b: mem[b + 5], b + 1: mem[b + 6], b + 2: mem[b + 7], b + 3: mem[b + 8], b + 4: mem[b + 9]})
        if k == 'erase':
            m2.update({b: mem[b + 5], b + 1: mem[b + 6], b + 2: mem[b + 7], b + 3: mem[b + 8], b + 4: mem[b + 9]})
        if k == 'draw':
            m2.update({b: 255, b + 3: 200})
        fl, ns, mem, _ = _case(patch, (sp[0], sp[1], sp[2], bytes(mem), ns), site, m2, ns=ns, ix=b, psite=psite)
        check('parity ' + k, fl)
    # 4. hide-all sites with every kind of sprite up, the swap at both ends
    full = pairs[-1][4]
    for kind in ('room', 'start', 'exit'):
        site = [a for a, k in KIND.items() if k == kind][0]
        fl, *_ = _case(patch, base, site, ns=full.copy(), psite=psite)
        check('hide all at ' + kind, fl)
    sw = _pick(states, 'swap')
    for r in (0, NREC - 2):
        if sw:
            fl, *_ = _case(patch, sw[0], SWAP, ns=sw[0][4].copy(), ix=FIGS + r * RECLEN, psite=psite)
            check('swap at record %d' % r, fl)
    return c


def _image_table(mem):
    gfx = mem[S('local.gfx.base_var'):S('local.gfx.base_var') + 2]
    t = gfx[0] | gfx[1] << 8
    return [(mem[t + 2 * i], mem[t + 2 * i + 1]) for i in range(15)]


def _patched_hooks(patch, sym, off, new):
    b = bytearray(patch.hooks)
    a = patch.syms[sym] - SCRATCH + off
    b[a:a + len(new)] = new
    return bytes(b)


def negative_patches(patch):
    """[(name, a broken Patch)]: each one fails somewhere the recording or the unit cases go."""
    out = []

    def variant(name, hooks=None, omit=()):
        v = Patch(patch.prof, hooks if hooks is not None else patch.hooks)
        v.omit = set(omit)
        out.append((name, v))
    variant('pair exit forgets the hide and the flip', _patched_hooks(patch, 'neg_pair', 3, b'\xc9\x00\x00'))
    variant('erase exit forgets the hide', _patched_hooks(patch, 'neg_erase', 0, b'\xc9\x00\x00'))
    variant('colour: palette offset not the type', _patched_hooks(patch, 'neg_col', 0, b'\x00\x00'))
    variant('sprite X not masked to even', _patched_hooks(patch, 'neg_x', 0, b'\xe6\xff'))
    variant('hide the wrong slot', _patched_hooks(patch, 'neg_hide', 0, b'\x00'))
    variant('room draw without the hide', omit=('room',))
    variant('start without the hide', omit=('start',))
    variant('exit to BASIC without the hide', omit=('exit',))
    variant('depth sort without the map swap', omit=('swap',))
    return out


def negative_real(patch, rzx_path, states, stop=2500):
    """Each broken patch against the real recording (to its first failure) and then the unit cases. -> [(name, where, count)]."""
    res = []
    for name, v in negative_patches(patch):
        c, ex = verify(v, rzx_path, stop=stop, first_fail=True)
        k = sum(1 for key in c if key.endswith('!'))
        where = 'recording'
        if not k:
            u = unit_tests(v, states, neg=False)
            k = sum(1 for key in u if key.endswith('!'))
            where = 'unit cases'
        res.append((name, where if k else 'NOT DETECTED', k))
    return res


def auto(a, z80, name, out, say):
    from . import runchecks
    say('Game      : %s' % name)
    say('Engine    : antiquity_jones (the one XOR plotter wrapped at its four call sites; two sprites a figure record; ULA untouched; 128K, hooks in the free RAM hole)')
    ok, patch = build(str(z80), str(out), name, say)
    say('Colours   : %s' % '; '.join(v[1] for v in COLOURS.values()))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['pair'] or not c['pixels checked under sprites']:
            fails['no figure plotted: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        nr = negative_real(patch, r, states, stop=min(quick or 1200, 1200))
        missed = [n for n, w, _k in nr if w == 'NOT DETECTED']
        runchecks.negatives(runchecks.RUN, {n: w != 'NOT DETECTED' for n, w, _k in nr})
        runchecks.measured(runchecks.RUN, 'plot events compared with the plotter\'s own pixels', c['pair'] + c['draw'] + c['erase'],
                           sum(v for k, v in c.items() if k.endswith('!')))
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught (%s)' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if isinstance(v, int) and not k.endswith('!')), len(nr) - len(missed),
            len(nr), '; '.join('%s: %s' % (n, w) for n, w, _k in nr)))
        fr = max(c['frames'], 1)
        say('Pace      : hook time per frame mean %.0f T at 3.5 MHz (%.2f %% of a 70,908 T frame), worst single event %d T' % (
            c['hook T'] / fr, 100.0 * c['hook T'] / fr / 70908, c['most hook T in one event']))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d plots (%d pair, %d draw, %d erase), %d sort swaps, %d room draws, %d start, %d exit, %d pixels the game\'s plots '
            'change all under a sprite, %d figure attribute writes, %d frame-wait checks, most sprites %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['pair'] + c['draw'] + c['erase'], c['pair'], c['draw'], c['erase'], c['swap'], c['room'],
                c['start'], c['exit'], c['pixels checked under sprites'], c['figure attribute writes'], c['wait checks'], c['most sprites'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
