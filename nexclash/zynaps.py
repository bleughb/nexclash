"""Zynaps (Hewson, 48K) - engine 'zynaps': the figures as hardware sprites.
Facts and design: games/zynaps.md; hooks: asm/zynaps_hooks.asm; the game's places: the sites table docs/sites/zynaps.json
(no game address stands in this module).

The row renderer races the beam and draws each row's figure list cell by cell after the row's tiles: an empty cell
(attribute AND 63 = 0) gets the figure colour and 8 pixel bytes, a scenery cell (8 and above) gets the figure ANDed in,
1-7 hides it. The build turns the empty-cell stores into LD A,(HL) (same length and time); the hook after the render
walks the same lists with the same depth rule and makes every empty-path cell a sprite cell (two cells of a strip per
4-bit 16 x 8 sprite, the figure's ink and paper), committed in one burst (lib/hlib_commit.asm). The screen wipe hides
every sprite. R is kept (the game reads it).
"""
import collections
import json
import os

from . import enginekit, hwaddr, runchecks, sitetable, visiblecheck

T = sitetable.load('zynaps')
S = T.site

ROM_ORG = 0x386E                # not-address: free bytes of the 48K ROM, alt ROM image 1
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
STATE = 21                      # not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside the hooks
RAM = hwaddr.BANK_SIZE
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
TAIL_ADDR = None                # the converter's choice (boot-checked in build)
PAGE_LEN = 0x2000               # not-address: the state page
V_DROP, V_N = 0x1F06, 0x1F07    # not-address: offsets in the state page
ULA_RGB = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]  # RRRGGGBB

RENDER_CALL, RENDER, FIG_ATTR = S('local.render.call'), S('local.render.entry'), S('local.figure.attr')
STORES, WIPE, FADE, ROWS = S('local.figure.stores'), S('local.wipe.entry'), S('local.wipe.fade'), S('local.rows')
RENDER_RET = RENDER_CALL + 3
SITES = {RENDER_CALL: ('e_render', 'render'), WIPE: ('e_wipe', 'wipe')}
RESUME = {RENDER_CALL: RENDER_RET, WIPE: FADE}
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
# the empty-cell stores: LD (HL),C at +3 of local.figure.attr, LD (HL),E / LD (HL),D in local.figure.stores
DSITE = {FIG_ATTR + 3: 0x7E}
DSITE.update({STORES + k: 0x7E for k in (0, 2, 5, 7, 10, 12, 15, 17)})
CMP = list(range(0, 24)) + [26, 27]     # all but T, MEMPTR (R included: the game reads R)


def load_profile():
    return enginekit.load_profile('zynaps')


def is_zynaps(snap):
    return T.accepts(snap)


class Patch:
    name = 'Zynaps figures -> hardware sprites (altrom + state page; the empty-cell stores removed)'

    def __init__(self, prof=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = SETUP_ORG
        if len(self.page_code) > 0x1C00:
            raise ValueError('state page code reaches the variables')
        self.hook_page_data = self.page_code
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True
        self.tail_addr = TAIL_ADDR
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        altpage = bytearray(rom[0x2000:RAM])
        altpage[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(altpage)
        self.sites = [(a, None, b'\xcd' + self.syms[sym].to_bytes(2, 'little')) for a, (sym, kind) in SITES.items()]
        for a, v in sorted(DSITE.items()):
            self.sites.append((a, None, bytes([v])))
        self.extra_banks = {}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Zynaps patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:             # the converter's snapshot has no machine field: the table reads this view
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Zynaps dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])
        self.extra_banks = {12: self.page + bytes(8192)}


def state_page(patch):
    p = bytearray(PAGE_LEN)
    p[:len(patch.hook_page_data)] = patch.hook_page_data
    return p


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    bad += check(plain, z80, None, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Plain     : %s  %s  tail %04X  boot %s' % (os.path.basename(plain), md5(plain), conv[1],
                                                     'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, TAIL_ADDR, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    bad2 += check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Sprites   : %s  %s  tail %04X  boot %s' % (os.path.basename(spr), md5(spr), conv[1],
                                                     'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


# ---------------------------------------------------------------------------------------------
# machines: the original, the model (the empty-cell stores only) and the patched game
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
    """The patched machine: alt ROM below the RAM, the sites patched, the state page at slot 0 when NR 0x50 = STATE."""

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


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:RAM] = patch.page
    return alt


def _nm():
    from .hooklib import NextModel
    from skoolkit.simulator import Simulator

    class NM(NextModel):
        def nextreg(self, reg, v):
            NextModel.nextreg(self, reg, v)
            if reg == 0x40:
                self.palidx = v
            elif reg == 0x41:
                self.pal[self.palidx] = v
                if not self.nr.get(0x43, 0) & 0x80:
                    self.palidx = (self.palidx + 1) & 255
    nm = NM(Simulator(bytearray(65536), {}), speed=0)
    nm.nr[0x50], nm.nr[0x43], nm.nr[0x15] = 0xFF, 0x20, 0
    nm.pal, nm.palidx = bytearray(256), 0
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
    def __init__(self):
        self.ports = []

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        self.ports.append((port, value))


def _run(sim, stop, limit=600000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


STUB_SP = 0xFFF0                # not-address: the stack of the verifier's own machine for the setup run


def setup_machine(patch):
    """The Next model and state page as the stub leaves them: the setup run once."""
    from skoolkit.simulator import Simulator
    nm = _nm()
    mem = bytearray(65536)
    mem[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
    sim = Simulator(mem, {'SP': STUB_SP, 'PC': SETUP_ORG})
    _bind(nm, sim)
    mem[STUB_SP], mem[STUB_SP + 1] = 0xFE, 0xFF
    _run(sim, STUB_SP + 0xE, 400000)
    nm.set_speed(0)
    return nm, state_page(patch)


# ---------------------------------------------------------------------------------------------
# pictures: the ULA screen and the sprites over it, as RGB per pixel
# ---------------------------------------------------------------------------------------------

def _addr(x, y):
    return hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3


def _ula(get, x, y):
    a = get(hwaddr.SCREEN + hwaddr.SCREEN_SIZE + (y >> 3) * 32 + (x >> 3))
    on = get(_addr(x, y)) >> (7 - (x & 7)) & 1
    c = a & 7 if on else a >> 3 & 7
    return ULA_RGB[c + (8 if a & 0x40 else 0)]


def sprite_pixels(nm):
    """{(x, y) screen pixel: RGB} of every visible sprite (higher numbers on top)."""
    px = {}
    for i in range(128):
        a = nm.attrs[i]
        if not a[3] & 0x80:
            continue
        x0, y0 = (a[0] | (a[2] & 1) << 8) - 32, (a[1] | (a[4] & 1) << 8) - 32
        if not a[4] & 0x80:
            px[('8-bit sprite', i)] = 0
            continue
        n = (a[3] & 63) << 1 | (a[4] >> 6 & 1)
        for r in range(16):
            for k in range(8):
                b = nm.pattern[n * 128 + r * 8 + k]
                for j, v in ((0, b >> 4), (1, b & 15)):
                    if v != (nm.nr.get(0x4B, 0xE3) & 15):
                        px[(x0 + 2 * k + j, y0 + r)] = nm.pal[v]
    return px


SCREEN_ALL = (hwaddr.SCREEN, hwaddr.SCREEN + hwaddr.SCREEN_SIZE + hwaddr.ATTR_SIZE)


def picture_check(get_o, get_m, nm, c):
    """The original screen against the model's ULA screen with the sprites over it; -> failures."""
    fl = []
    spx = sprite_pixels(nm)
    if any(isinstance(k[0], str) for k in spx):
        return ['an 8-bit sprite shown']
    cells = set()
    for a in range(hwaddr.SCREEN, hwaddr.SCREEN + hwaddr.SCREEN_SIZE):
        if get_o(a) != get_m(a):
            y = (a >> 5 & 0xC0) | (a >> 8 & 7) | (a >> 2 & 0x38)
            cells.add(((a & 31), y >> 3))
    for a in range(hwaddr.SCREEN + hwaddr.SCREEN_SIZE, hwaddr.SCREEN + hwaddr.SCREEN_SIZE + hwaddr.ATTR_SIZE):
        if get_o(a) != get_m(a):
            cells.add(((a - hwaddr.SCREEN - hwaddr.SCREEN_SIZE) & 31, (a - hwaddr.SCREEN - hwaddr.SCREEN_SIZE) >> 5))
    scells = collections.defaultdict(set)
    for (x, y), rgb in spx.items():
        if 0 <= x < 256 and 0 <= y < 192:
            cells.add((x >> 3, y >> 3))
            scells[(x >> 3, y >> 3)].add(rgb)
        else:
            fl.append('sprite pixel off the screen')
            break
    # standing answer 4, per frame: a sprite's colours are the colours the original shows in the cell it lands on at this
    # moment (its ink and paper, bright included; black ignored); visible colour cells: the build's ULA cell under a
    # sprite must not hold the figure colour the original painted there
    for (cx, cy), rgbs in scells.items():
        ao = get_o(hwaddr.SCREEN + hwaddr.SCREEN_SIZE + cy * 32 + cx)
        am = get_m(hwaddr.SCREEN + hwaddr.SCREEN_SIZE + cy * 32 + cx)
        br = 8 if ao & 0x40 else 0
        shown = {ULA_RGB[(ao & 7) + br], ULA_RGB[(ao >> 3 & 7) + br]}
        c['visible colour cells checked'] += 1
        if ao != am:
            c['visible colour cells: original painted the figure colour'] += 1
        if am & 63 and am == ao:
            c['visible colour cells: build cell holds the figure colour'] += 1
            fl.append('the ULA cell under a sprite still holds the figure colour at cell %d,%d (%02X)' % (cx, cy, am))
        if (rgbs - {0}) - shown:
            fl.append('sprite colour is not the on-screen colour at cell %d,%d (original attribute %02X)' % (cx, cy, ao))
        else:
            c['sprite colour = on-screen cell colour'] += 1
    bad = 0
    for cx, cy in cells:
        am = get_m(hwaddr.SCREEN + hwaddr.SCREEN_SIZE + cy * 32 + cx)
        ao = get_o(hwaddr.SCREEN + hwaddr.SCREEN_SIZE + cy * 32 + cx)
        for y in range(cy * 8, cy * 8 + 8):
            for x in range(cx * 8, cx * 8 + 8):
                c['figure pixels compared'] += 1
                want = _ula(get_o, x, y)
                got = spx.get((x, y))
                got = _ula(get_m, x, y) if got is None else got
                if want != got:
                    if am & 63 and y & 7 == 3 and (am != ao or (x, y) not in spx):   # a sprite, or an overflow cell on the ULA, over a star
                        c['known: star dot over a figure (the starfield XORs the figure, the sprite covers the star)'] += 1
                    else:
                        bad += 1
                        if bad == 1:
                            fl.append('picture differs at cell %d,%d pixel %d,%d (original %02X, shown %02X)' % (
                                cx, cy, x, y, want, got))
    c['figure cells compared'] += len(cells)
    c['max sprites shown'] = max(c['max sprites shown'], sum(1 for a in nm.attrs if a[3] & 0x80))
    return fl


# ---------------------------------------------------------------------------------------------
# one hook event: the original, the model and the patched game from the same state
# ---------------------------------------------------------------------------------------------

def event(patch, pc, get, R, nm, state, alt, psite, c):
    """-> failures. The Next model and the state page carry on (the build's own state)."""
    from .simpool import machine
    Sim = _rw()
    stop = RESUME[pc]
    kind = SITES[pc][1]
    fl = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run(so, stop):
        return ['original did not reach the resume point']
    ref = o
    sm = None
    if kind == 'render':
        md = _Ov(get, DSITE)
        sm = machine(Sim, md, list(R), 'c')
        sm.set_tracer(_NoPorts())
        if not _run(sm, stop):
            return ['model did not reach the resume point']
        for i in CMP:
            if so.registers[i] != sm.registers[i]:
                if i == 15:     # the drawer's depth branches and the starfield see attribute 0, not the figure colour
                    c['known: R differs from the original (the depth and starfield branches of figure cells)'] += 1
                elif i in (16, 17):   # the row timer A' (0x86B0 SUB 4) of the last row; the next render reloads it
                    c['known: AF\' differs from the original (the last row\'s timer; set again before any read)'] += 1
                else:
                    fl.append('model register %d differs' % i)
        for ad in set(o.ov) | set(md.ov):
            if o[ad] != md[ad] and not hwaddr.SCREEN <= ad < hwaddr.SCREEN + hwaddr.SCREEN_SIZE + hwaddr.ATTR_SIZE:
                fl.append('model differs outside the screen at %04X' % ad)
                break
        ref = md
    p = _OvP(get, alt, psite, nm, state)
    sp = machine(Sim, p, list(R), 'p')
    _bind(nm, sp)
    speed = nm.nr.get(7, 0)
    nm.c.clear()
    try:
        ok = _run(sp, stop)
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]]
    if not ok:
        return ['hook did not reach the resume point']
    rr = sm if kind == 'render' else so
    for i in CMP:
        if rr.registers[i] != sp.registers[i]:
            fl.append('register %d: %s %02X, patched %02X' % (i, 'model' if kind == 'render' else 'original',
                                                            rr.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if nm.nr.get(7, 0) & 3 != speed & 3:
        fl.append('speed not restored')
    if nm.nr.get(hwaddr.NR_MMU0) != 0xFF:
        fl.append('slot 0 left on the state page')
    top = sp.registers[12]
    for ad in set(p.ov) | set(ref.ov):
        if kind == 'render' and p[ad] != ref[ad] and SCREEN_ALL[0] <= ad < SCREEN_ALL[1]:
            if p[ad] == o[ad]:
                c['overflow bytes on the ULA (past the sprite limit, the original\'s own store)'] += 1   # ula_pair
                continue
            if ad < hwaddr.SCREEN + hwaddr.SCREEN_SIZE and ad >> 8 & 7 == 3 and bin(p[ad] ^ o[ad]).count('1') == 1:
                c['known: star dot under an overflow cell (the figure stored on the ULA covers the star)'] += 1
                continue
        if p[ad] != ref[ad] and not 0 < (top - ad) & 0xFFFF <= 64:      # below the stack pointer: the hook's own pushes
            fl.append('memory differs from the %s at %04X' % ('model' if kind == 'render' else 'original', ad))
            break
    for k, v in nm.c.items():
        if k.endswith('!'):
            fl.append(k[:-1])
    if kind == 'render':
        c['renders checked'] += 1
        fl += picture_check(o.__getitem__, p.__getitem__, nm, c)      # the build's ULA: the model's, plus any overflow cells
        c['drops'] = state[V_DROP]
    else:
        c['wipes checked'] += 1
        if any(a[3] & 0x80 for a in nm.attrs):
            fl.append('a sprite still shown after the wipe')
    return fl


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (the original); at every site the original, the model and the patched code from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = collections.defaultdict(list)
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    nm, state = setup_machine(patch)
    st = {'frame': 0}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 2000 == 0:
            progress(st['frame'], c)

    def on_pc(pc, sim):
        m = sim.memory
        R = list(sim.registers)
        if collect and len(states[pc]) < collect and (pc != RENDER_CALL or any(m[ROWS + 21 + 32 * r] for r in range(18))):
            states[pc].append((list(R), bytes(m[0:65536]), bytes(state), [list(a) for a in nm.attrs]))
        c['first %s frame' % SITES[pc][1]] = c['first %s frame' % SITES[pc][1]] or st['frame']
        for f in event(patch, pc, m.__getitem__, R, nm, state, alt, psite, c):
            fail(f.split(' at ')[0][:60], (pc, f))

    n, err = rzx.trace(rzx_path, set(SITES), on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return c, ex, states


# ---------------------------------------------------------------------------------------------
# unit cases (paths the recording does not reach) and negative controls
# ---------------------------------------------------------------------------------------------

def _case(patch, pc, R, mem, stt, attrs, speed=0, pc_at=None):
    """One event from a captured state; -> (failures, state page after, Next model, counter)."""
    nm, state = setup_machine(patch)
    state[0x1F00:0x2000] = stt[0x1F00:0x2000]
    for i, a in enumerate(attrs):
        nm.attrs[i] = list(a)
    nm.nr[0x15] = 1
    nm.set_speed(speed)
    R = list(R)
    if pc_at:
        R[24] = pc_at
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    c = collections.Counter()
    fl = event(patch, pc, bytes(mem).__getitem__, R, nm, state, alt, psite, c)
    return fl, state, nm, c


def unit_tests(patch, states):
    """-> Counter; failures end in 'FAIL!'."""
    u = collections.Counter()

    def check(name, ok):
        u[name + (' ok' if ok else ' FAIL!')] += 1
    rs = states.get(RENDER_CALL, [])
    for R, mem, stt, attrs in rs[-2:]:
        for speed in range(4):                      # every incoming speed: restored on the way out
            fl, st2, nm, c = _case(patch, RENDER_CALL, R, mem, stt, attrs, speed)
            check('render hook at speed %d' % speed, not fl)
    # the wipe with every sprite shown (a hide-type hook: not left to the recording), from a render state with
    # the PC and stack of a wipe call: all hidden, R and memory as the original
    for R, mem, stt, attrs in rs[-1:]:
        allon = [[40 + i, 40, 0, 0xC0 | i >> 1, 0x80 | (i & 1) << 6] if i < 64 else [0] * 5 for i in range(128)]
        st = bytearray(stt)
        st[0x1F05] = 64                             # HLIB_V_DB + 1: sprites shown
        fl, st2, nm, c = _case(patch, WIPE, R, mem, bytes(st), allon, 0, WIPE)
        check('wipe with 64 sprites shown', not fl and c['wipes checked'] == 1)
    return u


def _broken(patch, what):
    import copy
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    syms = {k: int(v, 16) for k, v in h['syms'].items()}

    def put(key, org, addr, new):
        b = bytearray(bytes.fromhex(h[key]))
        b[addr - org:addr - org + len(new)] = new
        h[key] = b.hex().upper()
    if what == 'figures not made':
        put('rom', ROM_ORG, syms['neg_render'], b'\x00\x00\x00')
    elif what == 'wipe leaves the sprites':
        put('rom', ROM_ORG, syms['neg_wipe'], b'\x00\x00\x00')
    elif what == 'bright dropped':
        put('page', 0, syms['neg_colour'], b'\xe6\x00')
    elif what == 'overflow fallback dropped':           # 4 sprites a frame, and the pairs past them are not stored on the ULA
        put('page', 0, syms['neg_max'] + 1, bytes([4]))
        put('page', 0, syms['neg_ovf'], b'\xc9\x00\x00')
    elif what == 'colour cache key dropped':            # every colour reads the cache entry of the first one made
        put('page', 0, syms['neg_ckey'], b'\xe6\x00')
    elif what == 'R not kept':
        k = syms['neg_render'] + 8 - ROM_ORG          # the operand of LD A,R_RENDER after CALL / POP IY / POP IX
        put('rom', ROM_ORG, ROM_ORG + k, bytes([(bytes.fromhex(h['rom'])[k] + 1) & 0x7F]))
    p = Patch(prof=prof)
    if what == 'empty-cell stores kept':
        p.sites = [s for s in p.sites if s[0] not in DSITE]
    return p


NEGATIVES = ('figures not made', 'wipe leaves the sprites', 'R not kept', 'empty-cell stores kept', 'bright dropped',
             'colour cache key dropped', 'overflow fallback dropped')


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=6)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['renders checked']:
        fails['no render reached: nothing verified'] = 1
    if first:
        visiblecheck.report(runchecks.RUN, 'per render: the ULA attribute of every cell under a visible sprite pixel, '
                            'build (model) against the original at the same moment', c['visible colour cells checked'],
                            c['visible colour cells: build cell holds the figure colour'],
                            c['visible colour cells: original painted the figure colour'])
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    missed = []
    if first:
        nstop = max(1500, c['first render frame'] + 300)
        if quick:
            nstop = min(quick, nstop)
        for nname, q in negative_patches(patch):
            cq = verify(q, r, stop=nstop)[0]
            uq = unit_tests(q, states)
            if not ({k for k, v in cq.items() if k.endswith('!')} or any(k.endswith('FAIL!') for k in uq)):
                missed.append(nname)
        runchecks.negatives(runchecks.RUN, {nn: nn not in missed for nn in NEGATIVES})
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught' % (len(NEGATIVES) - len(missed), len(NEGATIVES)))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    say('Verify    : %s  %d frames, %d renders (%d cells, %d pixels), %d wipes, max %d sprites, %d left out, '
        '%d known star dots -> %s' % (
            os.path.basename(r), c['frames'], c['renders checked'], c['figure cells compared'],
            c['figure pixels compared'], c['wipes checked'], c['max sprites shown'], c['drops'],
            sum(v for k, v in c.items() if k.startswith('known:')), 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    say('Colour    : %d visible colour cells checked, %d still hold a figure colour, the original painted %d; '
        '%d sprite cells in the on-screen colour' % (
            c['visible colour cells checked'], c['visible colour cells: build cell holds the figure colour'],
            c['visible colour cells: original painted the figure colour'], c['sprite colour = on-screen cell colour']))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : zynaps (figure cells as sprites after the beam-timed row render)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
