"""El Misterio del Nilo (Zigurat, 48K) - engine 'el_misterio_del_nilo': every moving figure as hardware sprites.
Facts and design: games/el_misterio_del_nilo.md; hooks: asm/el_misterio_del_nilo_hooks.asm; the game's places: the sites
table docs/sites/el_misterio_del_nilo.json (no game address stands in this module).

The game redraws a dirty window of a tile map into a buffer, composes each figure of its object list into the buffer
(mask, graphic byte pairs per column) and copies the window to the screen. The build turns the composer's store into
CP (HL) (same timing): the buffer keeps the scenery. The hook after each figure's set-up makes 16 x 16 sprites from
the record, the window hook marks the figures the new window covers as gone, and the hook at the copier's exit shows the
new sprites and hides the gone ones. A figure behind the foreground tiles (depth variable 0) has its pixels under
foreground cells removed.
"""
import collections
import json
import os

from . import hwaddr, runchecks, sitetable
from .detectors import el_misterio_del_nilo_load_profile as load_profile

T = sitetable.load('el_misterio_del_nilo')
S = T.site

ROM_ORG = 0x386E                # not-address: free bytes of the 48K ROM, alt ROM image 1
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
STATE = 21                      # not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside the hooks
RAM = hwaddr.BANK_SIZE
TAIL_ADDR = S('start.tail')      # zero in the snapshot and untouched in the whole recording (scan, games/el_misterio_del_nilo.md)
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
FIGS, SPOWN, SPATT, T1 = 0x1800, 0x1900, 0x1A00, 0x1000      # not-address: offsets in the state page
V_SPD, V_DROP, V_TOP, V_FN = 0x1E00, 0x1E01, 0x1E20, 0x1E23    # not-address: offsets in the state page
PAGE_LEN = 0x1E40               # not-address: size of the state page's used part
COLOURS = [0x00, 0xFC, 0xFF, 0xE3]    # RRRGGGBB: 0 -, 1 small figures (yellow), 2 explorers (white), 3 other large figures (magenta)
CLASS_NAMES = {1: 'small figure', 2: 'explorer', 3: 'other large figure'}

FIG_CALL, WIN_START, COP_EXIT = S('local.figure.call'), S('local.window.start'), S('local.copier.exit')
ROOM1, ROOM2, ROOM_COPY = S('local.room.call1'), S('local.room.call2'), S('local.room.copy')
STORE, COMP_END, COP_NEXT = S('local.composer.store'), S('local.composer.end'), S('local.copier.next')
WVARS, DEPTH, MAPB, BUF, OBJT = S('local.window.vars'), S('local.window.depth'), S('local.tilemap.base'), S('local.window.buffer'), S('local.objects.table')
CELL = S('local.window.cell')
SITES = {   # addr: (hook symbol, kind)
    FIG_CALL: ('e_fig', 'figure'), WIN_START: ('e_win', 'window'), COP_EXIT: ('e_commit', 'commit'),
    ROOM1: ('e_room', 'room'), ROOM2: ('e_room', 'room'),
}
OPS = {FIG_CALL: 0xCD, WIN_START: 0xCD, COP_EXIT: 0xC3, ROOM1: 0xCD, ROOM2: 0xCD}
RESUME = {FIG_CALL: FIG_CALL + 3, WIN_START: WIN_START + 3, COP_EXIT: COP_NEXT, ROOM1: ROOM_COPY, ROOM2: ROOM_COPY}
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
CMP = [i for i in list(range(0, 24)) + [26, 27] if i != 15]     # all but R (15; no LD A,R seen), T, MEMPTR


def tables():
    """T1 (4 x 256): byte v -> pattern byte k (pixels 2k, 2k + 1): 1 where v's bits 7-2k, 6-2k are set."""
    t1 = bytearray(1024)
    for k in range(4):
        for v in range(256):
            t1[k * 256 + v] = (v >> (7 - 2 * k) & 1) << 4 | (v >> (6 - 2 * k) & 1)
    return bytes(t1)


def is_el_misterio_del_nilo(snap):
    return T.accepts(snap)


class Patch:
    name = 'El Misterio del Nilo figures -> hardware sprites (altrom + state page; the composer keeps the scenery only)'

    def __init__(self, prof=None, colours=None, page_override=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(page_override or h['page'])
        setup = bytearray(bytes.fromhex(h['setup']))
        cols = colours or COLOURS
        o = self.syms['setup_end'] - SETUP_ORG - 4
        setup[o:o + 4] = bytes(cols)
        self.colours = list(cols)
        self.stub_extra = bytes(setup)
        self.setup_call = SETUP_ORG
        page = bytearray(PAGE_LEN)
        page[:len(self.page_code)] = self.page_code
        if len(self.page_code) > T1:
            raise ValueError('state page code reaches the tables')
        page[T1:T1 + 1024] = tables()
        self.hook_page_data = bytes(page)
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
        self.sites = []
        for a, (sym, kind) in SITES.items():
            self.sites.append((a, None, bytes([OPS[a]]) + self.syms[sym].to_bytes(2, 'little')))
        self.sites.append((STORE, bytes([0x77]), bytes([0xBE])))     # LD (HL),A -> CP (HL)
        self.extra_banks = {}

    def banks(self):
        return {12: self.page + bytes(8192)}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('El Misterio del Nilo patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the El Misterio del Nilo dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            if old is not None and bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])
        self.extra_banks = self.banks()


def state_page(patch):
    p = bytearray(8192)
    p[:len(patch.hook_page_data)] = patch.hook_page_data
    return p


def build(z80, out, name, say=print, colours=None):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    bad += check(plain, z80, None, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch(colours=colours)
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, TAIL_ADDR, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    bad2 += check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


# ---------------------------------------------------------------------------------------------
# machines: the original, the model (the composer's store only) and the patched game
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


def _dead(a, top):
    return 0 < (top - a) & 0xFFFF <= 64


def _run(sim, stop, limit=400000):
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
    _run(sim, STUB_SP + 0xE, 200000)
    nm.set_speed(0)
    return nm, state_page(patch)


# ---------------------------------------------------------------------------------------------
# truth: what the original composer draws for one figure
# ---------------------------------------------------------------------------------------------

def _window(get):
    return get(WVARS), get(WVARS + 1), get(WVARS + 2), get(WVARS + 3)


def figure_truth(get, R, patch_model=None):
    """({(x, y): 1 ink / 2 black} in sprite coordinates of the figure the original composer draws from this state,
    figure rect) from two runs with the window buffer all 0x00 and all 0xFF; foreground cells removed when the
    figure is behind them. None when a run does not end."""
    from skoolkit.simulator import Simulator
    x0, y0, w, h = _window(get)
    runs = []
    for val in (0, 0xFF):
        ov = _Ov(get)
        for i in range(w * h):
            ov[BUF + i] = val
        sim = Simulator(ov, {})
        sim.registers[:] = R
        if not _run(sim, COMP_END):
            return None, None
        runs.append(ov)
    behind = get(DEPTH) == 0
    out = {}
    for i in range(w * h):
        r, c = divmod(i, w)
        v0, v1 = runs[0][BUF + i], runs[1][BUF + i]
        cx, cy = x0 + c, (y0 + r) >> 3
        if behind and get(MAPB + cy * 0x40 + cx * 2) & 0x80:       # not-address: the tile map's row size
            continue
        for b in range(8):
            m = 0x80 >> b
            v = 1 if v0 & m else (2 if not v1 & m else 0)
            if v:
                out[(32 + cx * 8 + b, 32 + y0 + r)] = v
    return out, behind


def sprite_pixels(nm, attrs):
    """{(x, y): nibble} of 4-bit sprites given as attribute lists, sprite coordinates."""
    out = {}
    for a in attrs:
        x = a[0] + (a[2] & 1) * 256
        y = a[1]
        p = (a[3] & 63) * 2 + (a[4] >> 6 & 1)
        base = p * 128
        for j in range(16):
            for k in range(8):
                v = nm.pattern[base + j * 8 + k]
                if v >> 4:
                    out[(x + 2 * k, y + j)] = v >> 4
                if v & 15:
                    out[(x + 2 * k + 1, y + j)] = v & 15
    return out


def owners(state):
    return list(state[SPOWN:SPOWN + 128])


def attrs_of(state, s):
    return list(state[SPATT + 5 * s:SPATT + 5 * s + 5])


def fig_state(state, i):
    return list(state[FIGS + 8 * i:FIGS + 8 * i + 5])


def expected_class(ix):
    return 1 if ix < OBJT + 13 * 8 else (2 if ix < OBJT + 13 * 11 else 3)


# ---------------------------------------------------------------------------------------------
# one event
# ---------------------------------------------------------------------------------------------

def event(patch, pc, get, R, nm, state, alt, psite, dsite, c, truth_on=True):
    """-> failures. The Next model and the state page carry on (the build's own state)."""
    from .simpool import machine
    Sim = _rw()
    stop = RESUME[pc]
    kind = SITES[pc][1]
    fl = []
    st0 = bytes(state)
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run(so, stop):
        return ['original did not reach the resume point']
    truth = behind = None
    if kind == 'figure':
        # the composer's store: the model (store only) and the original agree on registers, time and memory outside
        # the buffer, from the figure's start to the composer's end
        a = _Ov(get)
        sa = machine(Sim, a, list(R), 'a')
        sa.set_tracer(_NoPorts())
        md = _Ov(get, dsite)
        sm = machine(Sim, md, list(R), 'c')
        sm.set_tracer(_NoPorts())
        if not (_run(sa, COMP_END) and _run(sm, COMP_END)):
            return ['composer did not reach its end']
        if STORE not in psite:
            fl.append('composer store not patched: the composer still draws the figures')
        x0, y0, w, h = _window(get)
        for i in CMP + [25]:
            if sa.registers[i] != sm.registers[i]:
                fl.append('model composer register %d differs' % i)
                break
        for ad in set(a.ov) | set(md.ov):
            if a.ov.get(ad, get(ad)) != md.ov.get(ad, get(ad)) and not BUF <= ad < BUF + w * h:
                fl.append('model composer differs outside the buffer at %04X' % ad)
                break
        if truth_on:
            truth, behind = figure_truth(get, R)
    p = _OvP(get, alt, psite, nm, state)
    sp = machine(Sim, p, list(R), 'p')
    _bind(nm, sp)
    speed = nm.nr.get(7, 0)
    nm.c.clear()
    t0 = nm.now()
    try:
        ok = _run(sp, stop)
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]]
    if not ok:
        return ['hook did not reach the resume point']
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if nm.nr.get(7, 0) & 3 != speed & 3:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    if nm.nr.get(hwaddr.NR_MMU0) != 0xFF:
        fl.append('slot 0 not given back')
    top = sp.registers[12]
    for ad in set(o.ov) | set(p.ov):
        if _dead(ad, top):
            continue
        vo, vp = o.ov.get(ad, get(ad)), p.ov.get(ad, get(ad))
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (ad, vo, vp))
            break
    c['events ' + kind] += 1
    c['T original ' + kind] += so.registers[25] - R[25]
    c['T patched ' + kind] += int(nm.now() - t0)
    o0, o1 = owners(st0), owners(state)
    f0 = [fig_state(st0, i) for i in range(32)]
    f1 = [fig_state(state, i) for i in range(32)]
    if kind == 'figure':
        ix = R[8] * 256 + R[9]
        x0, y0, w, h = _window(get)
        fx, fy, fc, fl_ = get(ix + 1), get(ix + 2), get(ix + 5), get(ix + 6)
        if not (x0 <= fx and fx + fc <= x0 + w and y0 <= fy and fy + fl_ <= y0 + h):
            fl.append('figure outside its window')
        new = [s for s in range(128) if o1[s] and not o0[s]]
        if state[V_DROP] != st0[V_DROP]:
            c['figures left out'] += 1
        elif truth is not None:
            at = [attrs_of(state, s) for s in new]
            shown = sprite_pixels(nm, at)
            if shown != truth:
                d = set(shown.items()) ^ set(truth.items())
                fl.append('sprite pixels differ from the original figure: %d pixels, e.g. %s' % (len(d), sorted(d)[:3]))
            else:
                c['figure pixels compared'] += len(truth)
                c['figures checked'] += 1
                k = expected_class(ix)
                if any(a[2] >> 4 != k for a in at):
                    fl.append('figure palette is not its class')
                c['class %d figures' % k] += 1
            if len({o1[s] for s in new}) > 1:
                fl.append('one figure owns two entries')
            for s in new:
                if f1[o1[s] - 1][0] != 3 or nm.attrs[s][3] & 0x80:
                    fl.append('new sprite shown before the commit')
    elif kind == 'window':
        x0, y0, w, h = _window(get)
        for i in range(32):
            s0, fx0, fy0, fx1, fy1 = f0[i]
            ov = s0 == 1 and fx0 < x0 + w and x0 < fx1 and fy0 < min(y0 + h, 255) and y0 < fy1
            if f1[i][0] != (2 if ov else s0):
                fl.append('figure %d state %d -> %d (overlap %s)' % (i, s0, f1[i][0], ov))
                break
        c['figures marked dead'] += sum(1 for i in range(32) if f0[i][0] == 1 and f1[i][0] == 2)
    elif kind in ('commit', 'room'):
        live = {s for s in range(128) if o1[s] and f1[o1[s] - 1][0] == 1}
        vis = {s for s in range(128) if nm.attrs[s][3] & 0x80}
        if kind == 'room':
            if vis or any(f[0] for f in f1) or any(o1):
                fl.append('room: sprites or figures left')
            else:
                c['room clears checked'] += 1
        else:
            if any(f[0] in (2, 3) for f in f1):
                fl.append('commit: figure left dead or new')
            if vis != live:
                fl.append('commit: shown sprites differ from the live figures (%d vs %d)' % (len(vis), len(live)))
            elif any(nm.attrs[s] != attrs_of(state, s) for s in live):
                fl.append('commit: attributes differ from the figures')
            else:
                c['commits checked'] += 1
                c['max sprites shown'] = max(c['max sprites shown'], len(vis))
            if not nm.nr.get(0x15, 0) & 1:
                fl.append('commit: sprite layer off')
    c['drops'] = state[V_DROP]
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
    dsite = {STORE: 0xBE}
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
        get = m.__getitem__
        R = list(sim.registers)
        if R[26]:
            fail('interrupts on at a hook site', (pc,))
        if collect and len(states[pc]) < collect:
            states[pc].append((list(R), bytes(m[0:65536]), bytes(state), [list(a) for a in nm.attrs]))
        for f in event(patch, pc, get, R, nm, state, alt, psite, dsite, c):
            fail(f.split(':')[0].split(' at ')[0][:60], (pc, f))

    n, err = rzx.trace(rzx_path, set(SITES), on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return c, ex, states


# ---------------------------------------------------------------------------------------------
# unit cases (paths the recording does not reach) and negative controls
# ---------------------------------------------------------------------------------------------

RUNTIME = ((FIGS, FIGS + 0x400), (V_SPD, V_SPD + 0x40))       # not-address: the state page's run-time bytes


def _case(patch, pc, R, mem, stt, attrs, speed=0, poke=None, mpoke=None, pc_at=None):
    """One event from a captured state; -> (failures, state page after, Next model)."""
    nm, state = setup_machine(patch)
    for lo, hi in RUNTIME:
        state[lo:hi] = stt[lo:hi]
    for k, v in (poke or {}).items():
        state[k] = v
    for i, a in enumerate(attrs):
        nm.attrs[i] = list(a)
    nm.nr[0x15] = 1
    nm.set_speed(speed)
    m2 = bytearray(mem)
    for k, v in (mpoke or {}).items():
        m2[k] = v
    R = list(R)
    if pc_at:
        R[24] = pc_at
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    c = collections.Counter()
    fl = event(patch, pc, m2.__getitem__, R, nm, state, alt, psite, {STORE: 0xBE}, c)
    return fl, state, nm, c


def unit_tests(patch, states):
    """-> Counter; failures end in 'FAIL!'."""
    u = collections.Counter()

    def check(name, ok):
        u[name + (' ok' if ok else ' FAIL!')] += 1
    for pc in SITES:
        for R, mem, stt, attrs in states.get(pc, [])[:2]:
            for speed in range(4):                      # every incoming speed: restored on the way out
                fl, st2, nm, c = _case(patch, pc, R, mem, stt, attrs, speed)
                check('%s hook at speed %d' % (SITES[pc][1], speed), not fl)
    for R, mem, stt, attrs in states.get(FIG_CALL, [])[:3]:
        # every figure entry in use: left out, counted, nothing made
        full = {FIGS + 8 * i: 1 for i in range(32)}
        fl, st2, nm, c = _case(patch, FIG_CALL, R, mem, stt, attrs, 0, full)
        check('figure with no figure entry left out', not fl and st2[V_DROP] == stt[V_DROP] + 1 and owners(st2) == owners(stt))
        # every sprite owned: left out too
        own = {SPOWN + i: 1 for i in range(128)}
        fl, st2, nm, c = _case(patch, FIG_CALL, R, mem, stt, attrs, 0, own)
        check('figure with no sprite left out', not fl and st2[V_DROP] > stt[V_DROP])
        # behind the foreground: the whole map under the window a foreground tile (pixels removed), then in front
        x0, y0, w, h = _window(mem.__getitem__)
        mp = {MAPB + (y0 // 8 + r) * 0x40 + (x0 + cc) * 2: 0x80 | mem[MAPB + (y0 // 8 + r) * 0x40 + (x0 + cc) * 2]
              for r in range(h // 8 + 1) for cc in range(w)}
        fl, st2, nm, c = _case(patch, FIG_CALL, R, mem, stt, attrs, 0, None, {**mp, DEPTH: 0})
        check('figure behind foreground tiles', not fl and c['figures checked'] == 1)
        fl, st2, nm, c = _case(patch, FIG_CALL, R, mem, stt, attrs, 0, None, {**mp, DEPTH: 1})
        check('figure in front of foreground tiles', not fl and c['figures checked'] == 1)
    for R, mem, stt, attrs in states.get(ROOM2, [])[:2]:
        allon = [[1, 2, 3, 0xC0, 0x80] if i < 16 else [0] * 5 for i in range(128)]
        shown = {FIGS + 8 * i: 1 for i in range(4)}
        shown.update({SPOWN + i: 1 + i // 4 for i in range(16)})
        shown.update({V_TOP: 16, V_FN: 4})              # the hooks look no further than these two limits
        fl, st2, nm, c = _case(patch, ROOM2, R, mem, stt, allon, 0, shown)
        check('room copy with figures shown', not fl and c['room clears checked'] == 1)
        fl, st2, nm, c = _case(patch, ROOM1, R, mem, stt, allon, 0, shown, None, ROOM1)
        check('first room caller with figures shown', not fl and c['room clears checked'] == 1)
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
        put('rom', ROM_ORG, syms['neg_fig'], b'\x00\x00\x00')
    elif what == 'window marks nothing':
        put('rom', ROM_ORG, syms['neg_win'], b'\x00\x00\x00')
    elif what == 'commit shows nothing':
        put('rom', ROM_ORG, syms['neg_commit'], b'\x00\x00\x00')
    elif what == 'room leaves the sprites':
        put('rom', ROM_ORG, syms['neg_room'], b'\x00\x00\x00')
    p = Patch(prof=prof, colours=patch.colours)
    if what == 'composer still draws the figures':
        p.sites = [s for s in p.sites if s[0] != STORE]
    if what == 'foreground not removed':
        q = bytearray(bytes.fromhex(prof['hooks']['page']))
        i = q.find(bytes([0xCB, 0x7E, 0x28]))
        q[i:i + 2] = b'\xAF\x00'
        p = Patch(prof=prof, colours=patch.colours, page_override=q.hex())
    return p


NEGATIVES = ('figures not made', 'window marks nothing', 'commit shows nothing', 'room leaves the sprites',
             'composer still draws the figures', 'foreground not removed')


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=6)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['figures checked'] or not c['commits checked']:
        fails['no figure or commit reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    missed = []
    if first:
        for nname, q in negative_patches(patch):
            cq = verify(q, r, stop=min(quick or 1500, 1500))[0]
            uq = unit_tests(q, states)
            if not ({k for k, v in cq.items() if k.endswith('!')} or any(k.endswith('FAIL!') for k in uq)):
                missed.append(nname)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm in NEGATIVES})
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught' % (len(NEGATIVES) - len(missed), len(NEGATIVES)))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    say('Verify    : %s  %d frames, %d figures (%d pixels), %d commits, %d room clears, max %d sprites, %d left out, '
        'time patched/original figure %d/%d T -> %s' % (
            os.path.basename(r), c['frames'], c['figures checked'], c['figure pixels compared'], c['commits checked'],
            c['room clears checked'], c['max sprites shown'], c['drops'], c['T patched figure'], c['T original figure'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : el_misterio_del_nilo (figures as sprites made after each figure set-up, shown at the copier exit)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
