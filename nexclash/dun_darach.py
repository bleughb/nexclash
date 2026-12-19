"""Dun Darach (Gargoyle Games, 48K) - engine 'dun_darach': the hero and the street people as hardware sprites.
Facts and design: games/dun_darach.md; hooks: asm/dun_darach_hooks.asm; the game's places: the sites table
docs/sites/dun_darach.json (no game address stands in this module).

The game composes a back buffer (34 bytes a line), copies it to the screen at the start of each cycle, erases the
figures by save-under and draws them again: the hero at a fixed place (mask then graphic), the street people through
a shared plotter (mode 0: masked, save-under, nibble positions, clipped). The build turns every figure store into NOP
(the buffer keeps the scenery); the hero hook copies the hero's graphic into a clean scratch buffer, the figure hook
runs the shared plotter's copy (in the hook page, its buffer base and save list moved) into the same scratch buffer;
the scratch rectangle becomes 16 x 16 sprites, shown by the hook after the next window copy.
"""
import collections
import json
import os

from . import hwaddr, runchecks, sitetable

T = sitetable.load('dun_darach')
S = T.site

ROM_ORG = 0x386E                # not-address: free bytes of the 48K ROM, alt ROM image 1
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
STATE = 21                      # not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside the hooks
RAM = hwaddr.BANK_SIZE
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
COPY, T1, SCR, SLIST, STAGE = 0x0800, 0x0C00, 0x1000, 0x1BB0, 0x1E00     # not-address: state page offsets
V_SPD, V_DROP, V_N, V_SHOWN, V_HALF = 0x1F40, 0x1F41, 0x1F42, 0x1F43, 0x1F44   # not-address: state page offsets
V_W, V_H = 0x1F48, 0x1F49     # not-address: state page offsets (the last rectangle's bytes and lines)
PAGE_LEN = 0x1F60               # not-address: the state page's used part
STRIDE, LINES = 34, 80          # not-address: back buffer bytes a line, window lines (screen y 48-127)
TOP = 48                        # not-address: screen line of the buffer's line 0
COLOURS = [0x00, 0x00, 0x00, 0x00]  # RRRGGGBB: 1 the hero, 2 street people: black, the window ink (attr 0x28 in 99% of window cells)
CLASS_NAMES = {1: 'hero', 2: 'street figure'}
ZXCOL = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]   # ink + 8 bright
ATTR, FRAMES_SV = hwaddr.ATTR, hwaddr.FRAMES
VISIBLE_METHOD = ('per figure draw, the window colour cells under its pixels: a cell holds a figure colour when the '
                  'build\'s back buffer (copied to the ULA) holds figure pixels there; per window copy, each figure\'s '
                  'sprite colour against the ink the original shows under its pixels (most common ink when it spans '
                  'cells of different ink; ink = paper = black cells ignored)')

COP_CALL, COP_ENTRY, COP_JUMP = S('local.copier.call'), S('local.copier.entry'), S('local.copier.jump')
HERO_DRAW, HERO_DONE, HERO_NEXT = S('local.hero.draw'), S('local.hero.done'), S('local.hero.next')
FIG_CALL, PLOT = S('local.street.call'), S('local.street.plotter')
PLOT_END = PLOT + len(T.expected('local.street.plotter'))
BUF, SLIST_GAME = S('local.window.buffer'), S('local.save.list')
BUF_END = BUF + STRIDE * LINES
STORES = {S('local.hero.store'): 0x77, S('local.street.store0'): 0x77, S('local.street.store1'): 0x12,
          S('local.street.store2'): 0x12}
SITES = {COP_CALL: ('e_commit', 0xCD), HERO_DONE: ('e_hero', 0xC3), FIG_CALL: ('e_fig', 0xCD), COP_JUMP: ('e_commit', 0xC3)}
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
from .hooklib import CMP        # noqa: E402  all but R (the game reads no R: A1 notes), T, MEMPTR

_JP = {0xC3, 0xC2, 0xCA, 0xD2, 0xDA, 0xE2, 0xEA, 0xF2, 0xFA, 0xCD, 0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC}


def _profile_path():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', 'dun_darach.json')


def load_profile():
    with open(_profile_path()) as f:
        return json.load(f)


def tables():
    """T1 (4 x 256): byte v -> 4-bit pattern byte k (pixels 2k, 2k + 1): 1 where v's bits 7-2k, 6-2k are set."""
    t1 = bytearray(1024)
    for k in range(4):
        for v in range(256):
            t1[k * 256 + v] = (v >> (7 - 2 * k) & 1) << 4 | (v >> (6 - 2 * k) & 1)
    return bytes(t1)


def plotter_copy(mem):
    """The shared plotter (from the game's own bytes) relocated to COPY: its jumps into itself moved, its buffer base
    -> SCR and its save list -> SLIST. Refuses any other 16-bit operand inside the routine."""
    from .simrun import disasm
    code = bytearray(mem[PLOT:PLOT_END])
    moved = {BUF: SCR, SLIST_GAME: SLIST}
    seen = collections.Counter()
    a = PLOT
    while a < PLOT_END:
        n = disasm(mem, a)[1]
        op = mem[a]
        if n == 3 and op in _JP:
            t = mem[a + 1] | mem[a + 2] << 8
            if PLOT <= t < PLOT_END:
                t = t - PLOT + COPY
                code[a + 1 - PLOT:a + 3 - PLOT] = t.to_bytes(2, 'little')
                seen['jump'] += 1
        else:
            for k in range(1, n - 1):
                w = mem[a + k] | mem[a + k + 1] << 8
                if w in moved and (n == 3 and k == 1 or n == 4 and k == 2):
                    code[a + k - PLOT:a + k + 2 - PLOT] = moved[w].to_bytes(2, 'little')
                    seen[w] += 1
                elif PLOT <= w < PLOT_END and n >= 3 and k == n - 2:
                    raise ValueError('plotter copy: operand %04X at %04X points into the routine' % (w, a))
        a += n
    if seen[BUF] != 1 or seen[SLIST_GAME] != 1 or a != PLOT_END:
        raise ValueError('plotter copy: buffer base / save list operand not found once (%s)' % dict(seen))
    return bytes(code)


def _view(mem):
    class View:
        machine = '48K'
        memory = bytes(mem)
    return View


def is_dun_darach(snap):
    try:
        if T.accepts(snap):
            return True
    except Exception:
        pass
    try:
        from .simrun import addr_view
        return not T.check(_view(addr_view(snap)))
    except Exception:
        return False


class Patch:
    name = 'Dun Darach hero and street people -> hardware sprites (altrom + state page; figure stores off)'

    def __init__(self, prof=None, colours=None, page_override=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(page_override or h['page'])
        if len(self.page_code) > COPY:
            raise ValueError('state page code reaches the plotter copy')
        setup = bytearray(bytes.fromhex(h['setup']))
        cols = colours or COLOURS
        o = self.syms['setup_end'] - SETUP_ORG - 4
        setup[o:o + 4] = bytes(cols)
        self.colours = list(cols)
        self.stub_extra = bytes(setup)
        self.setup_call = SETUP_ORG
        self.hook_page_data = b''
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20 + 95]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        altpage = bytearray(rom[0x2000:RAM])
        altpage[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(altpage)
        self.sites = []
        for a, (sym, op) in SITES.items():
            self.sites.append((a, None, bytes([op]) + self.syms[sym].to_bytes(2, 'little')))
        for a, old in STORES.items():
            self.sites.append((a, bytes([old]), b'\x00'))
        self.extra_banks = {}

    def page_bytes(self, mem):
        page = bytearray(PAGE_LEN)
        page[:len(self.page_code)] = self.page_code
        page[COPY:COPY + PLOT_END - PLOT] = plotter_copy(mem)
        page[T1:T1 + 1024] = tables()
        return bytes(page)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Dun Darach patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        mem = bytes(RAM) + bytes(ram)
        bad = T.check(_view(mem))
        if bad:
            raise ValueError('not the Dun Darach dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.hook_page_data = self.page_bytes(mem)
        for a, old, new in self.sites:
            if old is not None and bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])
        from . import tailplace
        self.tail_info = tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {12: self.page + bytes(8192)}


def build(z80, out, name, say=print, colours=None):
    import hashlib
    from . import z80tonex as zt
    from . import tailplace
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, None, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    bad += check(plain, z80, None, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch(colours=colours)
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    say(tailplace.line(patch.tail_info))
    bad2 = tailplace.boot_check(spr, z80, patch) + tailplace.boot_check(spr, z80, patch, nexload=True)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


# ---------------------------------------------------------------------------------------------
# machines: the original and the patched game (alt ROM, sites, the state page at slot 0 when MMU0 = STATE)
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov; writes below the RAM are counted and dropped."""

    def __init__(self, get, psite=None):
        self.get, self.ov, self.romw, self.psite = get, {}, 0, psite or {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvP(_Ov):
    def __init__(self, get, alt, psite, nm, state):
        _Ov.__init__(self, get, psite)
        self.alt, self.nm, self.state = alt, nm, state

    def __getitem__(self, a):
        if a < RAM:
            if a < 0x2000 and self.nm.nr.get(hwaddr.NR_MMU0) == STATE:
                return self.state[a]
            return self.alt[a]
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < 0x2000 and self.nm.nr.get(hwaddr.NR_MMU0) == STATE:
            self.state[a] = v
        else:
            _Ov.__setitem__(self, a, v)


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:RAM] = patch.page
    return alt


def _nm(speed=0):
    """The Next model, with the first sprite palette's writes kept in nm.pal (index -> RRRGGGBB)."""
    from .hooklib import NextModel
    from skoolkit.simulator import Simulator
    nm = NextModel(Simulator(bytearray(65536), {}), speed=speed)
    nm.nr[0x50] = 0xFF
    nm.pal, inner, at = {}, nm.nextreg, [0]

    def nextreg(reg, v):
        if reg == 0x40:
            at[0] = v
        elif reg == 0x41 and nm.nr.get(0x43, 0) & 0x70 == 0x20:
            nm.pal[at[0]] = v
            if not nm.nr[0x43] & 0x80:
                at[0] = (at[0] + 1) & 255
        inner(reg, v)
    nm.nextreg = nextreg
    return nm


def _bind(nm, sim):
    from .z80n import install
    from skoolkit.simutils import T as TREG
    nm.real = nm.now()
    nm.sim, nm.R = sim, sim.registers
    nm.t_last = sim.registers[TREG]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _dead(a, top):
    return 0 < (top - a) & 0xFFFF <= 64


def _run(sim, stop, limit=2000000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


class Rig:
    """The patched side of a verify run: the hook state page and the Next (patterns, attributes) persist."""

    def __init__(self, patch, mem):
        from . import simpool
        from .sk import _rw_simulator
        self.patch, self.simpool, self.RW = patch, simpool, _rw_simulator()
        self.alt = _alt(patch)
        self.state = bytearray(8192)
        self.state[:PAGE_LEN] = patch.page_bytes(mem)
        self.psite = {}
        for a, old, new in patch.sites:
            for k, b in enumerate(new):
                self.psite[a + k] = b
        self.nm = _nm()
        self.figs = []                          # (first staged, end, pixels) of each figure since the last copy
        self.cost, self.frame_t, self.frame_b = {}, collections.Counter(), collections.Counter()
        self._setup(mem)

    def _setup(self, mem):
        m = bytearray(mem)
        m[SETUP_ORG:SETUP_ORG + len(self.patch.stub_extra)] = self.patch.stub_extra
        sim = self.RW(m, {})
        _bind(self.nm, sim)
        hl_call(sim, SETUP_ORG)
        self.nm.events[:] = []                  # the start-up's sprite hiding is not a commit

    def run(self, get, regs, pc, stop, speed=None):
        p = _OvP(get, self.alt, self.psite, self.nm, self.state)
        sim = self.simpool.machine(self.RW, p, list(regs), slot='p')
        if speed is not None:
            self.nm.nr[7] = speed
        _bind(self.nm, sim)
        sim.registers[24] = pc
        t0 = self.nm.now()
        ok = _run(sim, stop)
        self.last_t = self.nm.now() - t0
        return ok, p, sim


def hl_call(sim, addr, sp=0xFFF0):     # not-address: the verifier's own stack for the start-up run
    R, m = sim.registers, sim.memory
    R[12] = sp
    m[sp], m[sp + 1] = 0x00, 0x00
    R[24] = addr
    _run(sim, 0)


def _orig(get, regs, pc, stop):
    from . import simpool
    from skoolkit.simulator import Simulator
    o = _Ov(get)
    sim = simpool.machine(Simulator, o, list(regs), slot='o')
    sim.set_tracer(_NoPorts())
    sim.registers[24] = pc
    ok = _run(sim, stop)
    return ok, o, sim


def staged(state, n0, n1, nm):
    """Screen pixels (x, y) of staged sprites n0..n1-1 (their patterns from the Next's pattern RAM)."""
    px = set()
    for i in range(n0, n1):
        e = state[STAGE + 5 * i:STAGE + 5 * i + 5]
        px |= sprite_pixels(e, nm)
    return px


def sprite_pixels(e, nm):
    x = e[0] | (e[2] & 1) << 8
    y = e[1] | (e[4] & 1) << 8
    n = (e[3] & 63) << 1 | (e[4] >> 6 & 1)
    pat = nm.pattern[n * 128:n * 128 + 128]
    out = set()
    for r in range(16):
        for c in range(16):
            b = pat[r * 8 + c // 2]
            v = b >> 4 if c % 2 == 0 else b & 15
            if v:
                out.add((x - 32 + c, y - 32 + r))
    return out


def shown_pixels(nm):
    out = set()
    for a in nm.attrs:
        if a[3] & 0x80:
            out |= sprite_pixels(a, nm)
    return out


def _bit(get, x, y):
    a = BUF + (y - TOP) * STRIDE + x // 8
    return get(a) >> (7 - x % 8) & 1


# ---------------------------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------------------------

class _Abort(Exception):
    pass


def visible_cells(o, p, get, c):
    """Visible colour cells of one figure draw: the window cells (8 x 8 on the screen) where the original's buffer
    gained figure pixels; 'figure' when the build's buffer holds figure pixels there too (they would take the cell's
    colour on the ULA), 'original' for the original's."""
    cells = collections.defaultdict(lambda: [0, 0])
    for a in range(BUF, BUF_END):
        b0 = get(a)
        col = (a - BUF) % STRIDE
        if col >= 32:
            continue
        key = ((TOP + (a - BUF) // STRIDE) >> 3, col)
        if o[a] & ~b0 & 255:
            cells[key][0] = 1
        if p[a] & ~b0 & 255:
            cells[key][1] = 1
    for orig, built in cells.values():
        if orig or built:
            c['visible cells checked'] += 1
            c['visible cells original'] += orig
            c['visible cells figure'] += built


def colour_check(rig, o, c):
    """Per window copy: each figure's sprites carry the colour the original shows its pixels in at that moment (the
    attribute cells after the original's copy): the ink of the cells under its set pixels, the most common one when
    they differ; cells with ink = paper = black are left out."""
    fl = []
    for n0, n1, px in rig.figs:
        cnt = collections.Counter()
        for x, y in px:
            if 0 <= x < 256 and 0 <= y < 192:
                a = o[ATTR + (y >> 3) * 32 + (x >> 3)]
                if a & 0x3F:
                    cnt[(a & 7) | (a >> 3 & 8)] += 1
        if not cnt or n1 <= n0:
            c['colour moments with no coloured cell'] += 1
            continue
        top = cnt.most_common(2)
        if len(top) > 1:
            c['colour moments spanning inks'] += 1
            if top[0][1] == top[1][1]:
                c['colour moments tied'] += 1
        want = ZXCOL[top[0][0]]
        got = {rig.nm.pal.get((rig.state[STAGE + 5 * i + 2] >> 4) * 16 + 1) for i in range(n0, n1)}
        c['colour moments checked'] += 1
        c['colour %02X moments' % want] += 1
        if got != {want}:
            fl.append('sprite colour %s, the original shows %02X' % (sorted('%02X' % g if g is not None else '-' for g in got), want))
    return fl


def cost(rig, c, kind, extra, n0):
    """Pace and blitter numbers: the hook's own time a call (patched minus original, 3.5 MHz T), its block bytes
    (scratch copy, 128-byte 4-bit pattern uploads, sprite attributes), per frame."""
    f = c['frames']
    n = rig.state[V_N] - n0 if kind != 'commit' else 0
    if kind == 'hero':
        blk = rig.state[V_W] * rig.state[V_H] + 128 * n
    elif kind == 'figure':
        blk = 128 * n
    elif kind == 'commit':
        blk = 5 * rig.state[V_SHOWN]
    else:
        blk = 0
    st = rig.cost.setdefault(kind, {'calls': 0, 'T': 0.0, 'worst T': 0.0, 'bytes': 0, 'frames': collections.Counter()})
    st['calls'] += 1
    st['T'] += extra
    st['worst T'] = max(st['worst T'], extra)
    st['bytes'] += blk
    st['frames'][f] += 1
    rig.frame_t[f] += extra
    rig.frame_b[f] += blk


def event(rig, pc, get, R, c, ex, pend, kind, speed=None):
    """One hook event from the live state: original and patched to the meeting point, compared."""
    stop = {FIG_CALL: FIG_CALL + 3, HERO_DRAW: HERO_NEXT, HERO_DONE: HERO_NEXT, COP_CALL: COP_CALL + 3}.get(pc)
    if pc == COP_JUMP:                          # a tail jump: the meeting point is the return address on the stack
        stop = get(R[12]) | get((R[12] + 1) & 0xFFFF) << 8
    n0 = rig.state[V_N]
    shown0 = rig.state[V_SHOWN]
    ok1, o, so = _orig(get, R, pc, stop)
    ok2, p, sp = rig.run(get, R, pc, stop, speed)
    cost(rig, c, kind, rig.last_t - (so.registers[25] - R[25]), n0)
    fl = []
    if not ok1 or not ok2:
        fl.append('no return (%s %s)' % (ok1, ok2))
    ro, rp = so.registers, sp.registers
    for i in CMP:
        if ro[i] != rp[i]:
            fl.append('register %d %02X/%02X' % (i, ro[i], rp[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    top = ro[12]
    for a in set(o.ov) | set(p.ov):
        if o[a] == p[a] or _dead(a, top):
            continue
        if BUF <= a < BUF_END and kind in ('figure', 'hero'):
            continue
        fl.append('memory %04X %02X/%02X' % (a, o[a], p[a]))
        if len(fl) > 8:
            break
    if kind in ('figure', 'hero'):
        n1 = rig.state[V_N]
        sp_px = staged(rig.state, n0, n1, rig.nm)
        drawn, missing, extra = 0, 0, 0
        for a in range(BUF, BUF_END):
            ob, pb, b0 = o[a], p[a], get(a)
            if pb != b0:
                fl.append('buffer written %04X' % a)
                break
            if ob == b0:
                continue
            y, x0 = TOP + (a - BUF) // STRIDE, (a - BUF) % STRIDE * 8
            for k in range(8):
                ov_, bv = ob >> (7 - k) & 1, b0 >> (7 - k) & 1
                if ov_ and not bv:
                    drawn += 1
                    if x0 + k < 256 and (x0 + k, y) not in sp_px:
                        missing += 1
                elif bv and not ov_:
                    c['mask pixels'] += 1
        for (x, y) in sp_px:
            if not (TOP <= y < TOP + LINES and 0 <= x < STRIDE * 8) or not o[BUF + (y - TOP) * STRIDE + x // 8] >> (7 - x % 8) & 1:
                extra += 1
        if missing:
            fl.append('figure pixels missing %d of %d' % (missing, drawn))
        if extra:
            fl.append('sprite pixels not in the figure %d' % extra)
        visible_cells(o, p, get, c)
        c['figure pixels compared'] += drawn
        c[kind + 's checked'] += 1
        pend |= sp_px
        rig.figs.append((n0, n1, sp_px))
        c['max staged'] = max(c['max staged'], n1)
    elif kind == 'commit':
        vis = shown_pixels(rig.nm)
        if vis != pend:
            fl.append('shown sprites differ: %d shown, %d expected' % (len(vis), len(pend)))
        fl += colour_check(rig, o, c)
        rig.figs = []
        if not rig.nm.burst_ok():
            fl.append('attributes not in one burst')
        rig.nm.events[:] = []
        c['commits checked'] += 1
        if pc == COP_JUMP:
            c['area-change commits checked'] += 1
        c['max sprites shown'] = max(c['max sprites shown'], rig.state[V_SHOWN])
        pend.clear()
    else:
        c[kind + ' checked'] += 1
    if rig.nm.c.get('upload into a shown pattern!'):
        fl.append('upload into a shown pattern')
        rig.nm.c['upload into a shown pattern!'] = 0
    if fl:
        k = '%s mismatch!' % kind
        c[k] += 1
        if len(ex[k]) < 5:
            ex[k].append((c['frames'], hex(pc), fl[:6]))
    return not fl


def verify(patch, rzx_path, stop=None, collect=0, progress=None, abort=False):
    from .simrun import play_rzx
    c, ex = collections.Counter(), collections.defaultdict(list)
    states = collections.defaultdict(list)
    st = {'sim': None, 'rig': None, 'span': False}
    pend = set()
    kinds = {FIG_CALL: 'figure', HERO_DRAW: 'hero', HERO_DONE: 'no-hero', COP_CALL: 'commit', COP_JUMP: 'commit'}

    class H:
        def on_sim(self, sim):
            st['sim'] = sim

        def on_frame(self, n):
            c['frames'] = n
            if progress and n % 500 == 0:
                progress(n)

        def on_desync(self, f, e):
            c['desync at frame %d!' % f] += 1

        def before(self, pc):
            if pc not in kinds:
                return
            sim = st['sim']
            m = sim.memory
            if st['rig'] is None:
                st['rig'] = Rig(patch, bytes(m[a] for a in range(65536)))
            kind = kinds[pc]
            if pc == HERO_DRAW:
                st['span'] = True
            elif pc == HERO_DONE:
                if st['span']:
                    st['span'] = False
                    return
            get = m.__getitem__
            R = list(sim.registers)
            ok = event(st['rig'], pc, get, R, c, ex, pend, kind)
            if collect and len(states[kind]) < collect:
                states[kind].append((pc, R, bytes(m[a] for a in range(65536))))
            if not ok and abort:
                raise _Abort()
    try:
        play_rzx(rzx_path, H(), stop=stop)
    except _Abort:
        c['aborted at first failure'] += 1
    if st['rig'] is not None:
        c['drops'] = st['rig'].state[V_DROP]
        verify.cost = pace_lines(st['rig'], c['frames'])
    return c, ex, states


def pace_lines(rig, frames):
    """The B2 pace and blitter numbers from the replay's hook events."""
    out = []
    for kind, st in sorted(rig.cost.items()):
        n = st['calls']
        out.append('%s: %.2f calls a frame (worst %d), %.0f T a call (worst %.0f), %.0f block bytes a call' % (
            kind, n / max(frames, 1), max(st['frames'].values()), st['T'] / n, st['worst T'], st['bytes'] / n))
    if rig.frame_t:
        wf = max(rig.frame_t, key=rig.frame_t.get)
        out.append('worst frame %d: %.0f T in hooks, %d block bytes; mean %.0f T, %.0f bytes a frame' % (
            wf, rig.frame_t[wf], rig.frame_b[wf], sum(rig.frame_t.values()) / max(frames, 1),
            sum(rig.frame_b.values()) / max(frames, 1)))
    return out


def unit_tests(patch, states, neg=None):
    """Every collected event again at the four incoming clocks, from a fresh hook state each: the same result,
    the caller's speed back."""
    u = collections.Counter()
    cases = []
    for kind, lst in states.items():
        for pc, R, mem in lst:
            cases.append((kind, pc, R, mem))
            if kind == 'figure':                # the record's x one nibble on: the shifted path (EX AF,AF', EXX)
                m = bytearray(mem)
                ix = R[8] << 8 | R[9]
                for o in (5, 7):
                    w = (m[ix + o] | m[ix + o + 1] << 8) + 1
                    m[ix + o], m[ix + o + 1] = w & 255, w >> 8 & 255
                cases.append(('figure shifted', pc, R, bytes(m)))
    for kind, pc, R, mem in cases:
        if True:
            for speed in (0, 1, 2, 3):
                rig = Rig(patch, mem)
                c, ex = collections.Counter(), collections.defaultdict(list)
                get = mem.__getitem__
                pend = set()
                if kind == 'commit':
                    continue
                ok = event(rig, pc, get, R, c, ex, pend, kind.split()[0], speed)
                if rig.nm.nr.get(7, 0) & 3 != speed:
                    ok = False
                u['%s speed %d %s' % (kind, speed, 'ok' if ok else 'FAIL!')] += 1
    return u


def _steps(sim, stop, inject=None, limit=2000000):
    """_run, with one IM 1 interrupt accepted before the first instruction inject(sim) is true for (IFF on):
    PC pushed, PC = 0x0038, interrupts off. -> (returned, interrupt taken)."""
    from skoolkit.simutils import IFF, PC, SP
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n, took = 0, False
    while R[PC] != stop:
        if inject and not took and R[IFF] and inject(sim):
            sp = (R[SP] - 2) & 0xFFFF
            mem[sp], mem[(sp + 1) & 0xFFFF] = R[PC] & 255, R[PC] >> 8
            R[SP], R[PC], R[IFF], took = sp, 0x0038, 0, True
        ops[mem[R[PC]]]()
        n += 1
        if n > limit:
            return False, took
    return True, took


def irq_tests(patch, states):
    """A frame interrupt arriving inside a hook (state page in, interrupts on): the build defers it (isr at the page's
    0x0038, the ROM handler at LEAVE) and must end where the original ends with the same interrupt taken at the
    event's start: registers, memory (FRAMES and the keyboard state included), interrupts on again."""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import IFF
    u = collections.Counter()
    for kind, lst in states.items():
        for pc, R, mem in lst[:2]:
            if kind not in ('figure', 'hero') or not R[IFF]:
                continue
            stop = {FIG_CALL: FIG_CALL + 3, HERO_DRAW: HERO_NEXT}[pc]
            get = mem.__getitem__
            o = _Ov(get)
            from . import simpool
            so = simpool.machine(Simulator, o, list(R), slot='o')
            so.set_tracer(_NoPorts())
            so.registers[24] = pc
            ok1, t1 = _steps(so, stop, lambda s: True)
            for nth in (1, 40):
                rig = Rig(patch, mem)
                p = _OvP(get, rig.alt, rig.psite, rig.nm, rig.state)
                sp = rig.simpool.machine(rig.RW, p, list(R), slot='p')
                _bind(rig.nm, sp)
                sp.registers[24] = pc
                seen = [0]

                def inside(s, nth=nth, seen=seen, nm=rig.nm):
                    if s.registers[24] < 0x2000 and nm.nr.get(hwaddr.NR_MMU0) == STATE and s.registers[24] >= 0x40:
                        seen[0] += 1
                        return seen[0] >= nth
                    return False
                ok2, t2 = _steps(sp, stop, inside)
                fl = []
                if not (ok1 and ok2 and t1 and t2):
                    fl.append('no return or no interrupt (%s %s %s %s)' % (ok1, ok2, t1, t2))
                for i in CMP:
                    if so.registers[i] != sp.registers[i]:
                        fl.append('register %d' % i)
                top = so.registers[12]
                for a in set(o.ov) | set(p.ov):
                    if o[a] != p[a] and not _dead(a, top) and not (BUF <= a < BUF_END):
                        fl.append('memory %04X' % a)
                        break
                f0 = mem[FRAMES_SV] | mem[FRAMES_SV + 1] << 8
                if (p[FRAMES_SV] | p[FRAMES_SV + 1] << 8) != (f0 + 1) & 0xFFFF:
                    fl.append('FRAMES not counted')
                u['interrupt in %s (instruction %d) %s' % (kind, nth, 'ok' if not fl else 'FAIL!')] += 1
                if fl:
                    u['interrupt detail: %s' % '; '.join(fl[:3])] += 1
    return u


def _broken(patch, what):
    import copy
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    syms = {k: int(v, 16) for k, v in h['syms'].items()}

    def put(addr, new):
        b = bytearray(bytes.fromhex(h['rom']))
        b[addr - ROM_ORG:addr - ROM_ORG + len(new)] = new
        h['rom'] = b.hex().upper()
    page = None
    if what == 'hero not made':
        put(syms['neg_hero'], b'\x00\x00\x00')
    elif what == 'figures not made':
        put(syms['neg_fig'], b'\x00\x00\x00')
    elif what == 'commit shows nothing':
        put(syms['neg_commit'], b'\x00\x00\x00')
    elif what == 'scratch not cleared':
        q = bytearray(bytes.fromhex(h['page']))
        i = q.find(bytes([0x7E, 0x36, 0x00]))           # tile: LD A,(HL) / LD (HL),0
        q[i + 1:i + 3] = b'\x00\x00'
        page = q.hex()
    elif what == 'interrupt not deferred':
        q = bytearray(bytes.fromhex(h['page']))
        q[syms['neg_isr']:syms['neg_isr'] + 3] = b'\x00\x00\x00'        # isr: LD (V_PEND),A -> NOPs
        page = q.hex()
    cols = patch.colours
    if what == 'wrong colour':
        cols = [c ^ 0x02 for c in cols]                                 # every class one blue step off
    p = Patch(prof=prof, colours=cols, page_override=page)
    if what == 'street stores left on':
        p.sites = [s for s in p.sites if s[0] not in (S('local.street.store0'), S('local.street.store1'), S('local.street.store2'))]
    if what == 'area-change commit left out':
        p.sites = [s for s in p.sites if s[0] != COP_JUMP]
    if what == 'hero store left on':
        p.sites = [s for s in p.sites if s[0] != S('local.hero.store')]
    return p


NEGATIVES = ('hero not made', 'figures not made', 'commit shows nothing', 'scratch not cleared',
             'street stores left on', 'hero store left on', 'interrupt not deferred', 'wrong colour',
             'area-change commit left out')


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=4)
    pace = list(getattr(verify, 'cost', []))         # before the negative controls' replays replace it
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['figures checked'] or not c['heros checked'] or not c['commits checked']:
        fails['a figure, hero or commit never reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    u.update(irq_tests(patch, states))
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if not any(k.startswith('interrupt in') for k in u):
        fails['no deferred-interrupt case ran'] = 1
    if quick is None or quick > 3000:
        if not c['area-change commits checked']:
            fails['no area-change commit reached'] = 1
    if not c['colour moments checked']:
        fails['no figure colour checked'] = 1
    missed, outcome = [], {}
    if first:
        for nname, q in negative_patches(patch):
            uq = unit_tests(q, states)
            uq.update(irq_tests(q, states))
            caught = any(k.endswith('FAIL!') for k in uq)
            if not caught:                      # the replay only when the unit cases do not catch it
                cq = verify(q, r, stop=quick, abort=True)[0]
                caught = bool({k for k, v in cq.items() if k.endswith('!') and 'desync' not in k})
            outcome[nname] = caught
            if not caught:
                missed.append(nname)
        runchecks.negatives(runchecks.RUN, outcome)
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught' % (len(NEGATIVES) - len(missed), len(NEGATIVES)))
        from . import visiblecheck
        e = visiblecheck.report(runchecks.RUN, VISIBLE_METHOD, c['visible cells checked'], c['visible cells figure'],
                                c['visible cells original'])
        say('Visible   : %s; %d cells checked, %d still holding a figure colour, %d in the original -> %s' % (
            VISIBLE_METHOD[:60] + '...', c['visible cells checked'], c['visible cells figure'], c['visible cells original'],
            (e or {}).get('status', '?') if isinstance(e, dict) else e))
        if c['visible cells figure'] or not c['visible cells checked'] or not c['visible cells original']:
            fails['visible colour cells'] = 1
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    say('Verify    : %s  %d frames, %d street figures, %d heroes, %d no-hero, %d figure pixels (%d mask), %d commits, '
        '%d after an area change, max %d sprites, %d left out -> %s' % (
            os.path.basename(r), c['frames'], c['figures checked'], c['heros checked'], c['no-hero checked'],
            c['figure pixels compared'], c['mask pixels'], c['commits checked'], c['area-change commits checked'],
            c['max sprites shown'], c['drops'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
    say('Colour    : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(c.items()) if k.startswith('colour')))
    for line in pace:
        say('Pace      : %s' % line)
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:300]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : dun_darach (hero and street people as sprites made after each draw, shown after the window copy)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    rz = list(a.rzx or [])
    if not rz:                                  # a rebuild (records, mkrecord): the build and its boot checks only
        say('Verify    : no recording: build only, nothing verified')
    for i, r in enumerate(rz):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
