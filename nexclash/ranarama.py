"""Ranarama (Hewson, 48K) - engine 'ranarama': the moving figures as hardware sprites.
Facts and design: games/ranarama.md; hooks: asm/ranarama_hooks.asm; the game's places: the sites table
docs/sites/ranarama.json ("register": true; no game address stands in this module).

The game restores a work buffer from a clean copy, plots each figure into it with one plotter (records of 8-pixel
strips, OR or clear-under-shape) and copies the window to the screen. The build leaves the work buffer as the game
builds it (figures included, so any read-back stays exact), makes one or two 16 x 16 sprites from each record after
the three figure calls, and copies the window from the clean copy (scenery only) instead of the work buffer, then
shows the frame's sprites. The room show and the screen clear hide every sprite first.
"""
import collections
import json
import os

from . import enginekit, hwaddr, runchecks, sitetable

T = sitetable.load('ranarama')
S = T.site

ROM_ORG = 0x386E                # not-address: free bytes of the 48K ROM, alt ROM image 1
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
STATE = 21                      # not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside the hooks
RAM = hwaddr.BANK_SIZE
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
SPATT = 0x1400                  # not-address: offsets in the state page
V_SPD, V_CNT, V_PREV, V_BASE, V_DROP = 0x1E00, 0x1E06, 0x1E07, 0x1E08, 0x1E09    # not-address: state page offsets
PAGE_LEN = 0x1E30               # not-address: size of the state page's used part
COLOURS = [0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
#   RRRGGGBB, sprite palette indices 1-15: the Spectrum colours (bit 3 bright, 8 = black); a figure takes its cell's colour
CLASS_NAMES = {1: 'frog', 2: 'figure list 1', 3: 'figure list 2'}

FIG1, FIG2, FIG3 = S('local.figure.call1'), S('local.figure.call2'), S('local.figure.call3')
COPIER, ROOM, CLS = S('copier.entry'), S('local.room.show'), S('screen.clear')
CLEAN, WORKBUF = S('local.clean.copy'), S('local.work.buffer')
FX, FY = S('local.figure.x'), S('local.figure.y')
WCOL, WROW, WROWS, WWIDTH = S('local.window.col'), S('local.window.row'), S('local.window.rows'), S('local.window.width')
BUFPTR = S('local.window.bufptr')
SITES = {   # addr: (hook symbol, kind, opcode)
    FIG1: ('e_fig1', 'figure', 0xCD), FIG2: ('e_fig2', 'figure', 0xCD), FIG3: ('e_fig3', 'figure', 0xCD),
    COPIER: ('e_copy', 'commit', 0xC3), ROOM: ('e_room', 'room', 0xC3), CLS: ('e_cls', 'room', 0xC3),
}
INTERIORS = tuple(a + k for a in SITES for k in (1, 2)) + (COPIER + 3, CLS + 3)
CMP = list(range(0, 24)) + [26, 27]     # every register, R included (the game's random numbers read R at 0xB643), not T / MEMPTR


def load_profile():
    return enginekit.load_profile('ranarama')


def is_ranarama(snap):
    return T.accepts(snap)


class Patch:
    name = 'Ranarama figures -> hardware sprites (alt ROM + state page; the plotter keeps the scenery only)'

    def __init__(self, prof=None, colours=None, page_override=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(page_override or h['page'])
        setup = bytearray(bytes.fromhex(h['setup']))
        cols = colours or COLOURS
        o = self.syms['setup_end'] - SETUP_ORG - 15
        setup[o:o + 15] = bytes(cols)
        self.colours = list(cols)
        self.stub_extra = bytes(setup)
        self.setup_call = SETUP_ORG
        if len(self.page_code) > 0x1000:
            raise ValueError('state page code reaches the work image')
        page = bytearray(PAGE_LEN)
        page[:len(self.page_code)] = self.page_code
        self.hook_page_data = bytes(page)
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True         # the IM 2 jump (0x5B5B) lives in the printer buffer
        self.tail_addr = None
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
        self.sites = [(a, None, bytes([op]) + self.syms[sym].to_bytes(2, 'little')) for a, (sym, kind, op) in SITES.items()]
        self.extra_banks = {}

    def banks(self):
        return {12: self.page + bytes(8192)}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Ranarama patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:             # the converter's snapshot has no machine field: the table reads this 48K view
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Ranarama dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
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
    conv = zt.convert(z80, plain, None, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    bad += check(plain, z80, None, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch(colours=colours)
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    bad2 += check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


# ---------------------------------------------------------------------------------------------
# machines: the original and the patched game (alt ROM, state page at slot 0 inside the hooks)
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov; writes below the RAM are counted and dropped."""

    def __init__(self, get, psite=None, fill=None):
        self.get, self.ov, self.romw, self.psite, self.fill = get, {}, 0, psite or {}, fill or {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        if v is not None:
            return v
        v = self.fill.get(a)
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
            elif reg == 0x1C and v & 2:
                self.clip = []
            elif reg == 0x19:
                self.clip = (getattr(self, 'clip', []) + [v])[-4:]
    nm = NM(Simulator(bytearray(65536), {}), speed=0)
    nm.nr[0x50], nm.nr[0x43], nm.nr[0x15] = 0xFF, 0x20, 0
    nm.pal, nm.palidx, nm.clip = bytearray(256), 0, []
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


def _run(sim, stop, sp=None, limit=600000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop or (sp is not None and R[12] != sp):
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
    _run(sim, STUB_SP + 0xE, None, 200000)     # not-address: the return word the setup run pushed
    nm.set_speed(0)
    return nm, state_page(patch)


# ---------------------------------------------------------------------------------------------
# truth: what the original plotter draws for one figure, in screen sprite coordinates
# ---------------------------------------------------------------------------------------------

def window(get):
    """(x0, y0, x1, y1) of the game window in sprite coordinates (x1, y1 exclusive), buffer address, width, rows."""
    col, row, rows, w = get(WCOL), get(WROW), get(WROWS), get(WWIDTH)
    buf = get(BUFPTR) | get(BUFPTR + 1) << 8
    return (32 + 8 * col, 32 + row, 32 + 8 * col + 8 * w, 32 + row + rows), buf, w, rows


def figure_truth(get, R, stop, sp):
    """{(x, y): 1 ink / 2 black} the original plotter leaves in the window: two runs, buffer all 0x00 and all 0xFF."""
    from .simpool import machine
    Sim = _rw()
    rect, buf, w, rows = window(get)
    out = {}
    for fillv in (0x00, 0xFF):
        o = _Ov(get, None, {a: fillv for a in range(buf, buf + w * rows)})
        s = machine(Sim, o, list(R), 't%d' % fillv)
        s.set_tracer(_NoPorts())
        if not _run(s, stop, sp):
            return None
        for i in range(w * rows):
            v = o[buf + i]
            for b in range(8):
                on = v >> (7 - b) & 1
                xy = (rect[0] + (i % w) * 8 + b, rect[1] + i // w)
                if fillv == 0 and on:
                    out[xy] = 1
                elif fillv == 0xFF and not on:
                    out[xy] = 2
    return out


def colour_index(c):
    """Spectrum colour 0-15 (bit 3 bright) -> sprite palette index (black: 8)."""
    return c if c & 7 else 8


def ink_paper(a):
    b = a >> 3 & 8
    return colour_index(a & 7 | b), colour_index(a >> 3 & 7 | b)


def figure_attr(get, truth):
    """The colour cell a figure takes: the screen attribute (AND 0x7F) under most of its visible pixels, black cells
    (ink and paper 0) left out, ties to the lower attribute, none -> 0. -> (attr, {attr: pixels})."""
    cnt = collections.Counter()
    for (x, y) in truth:
        a = get(hwaddr.ATTR + 32 * ((y - 32) >> 3) + ((x - 32) >> 3)) & 0x7F
        if a & 0x3F:
            cnt[a] += 1
    if not cnt:
        return 0, cnt
    return min(cnt, key=lambda a: (-cnt[a], a)), cnt


def sprite_pixels(nm, attrs, rect):
    """{(x, y): nibble} of 4-bit sprites given as attribute lists, inside rect."""
    out = {}
    for a in attrs:
        x = a[0] + (a[2] & 1) * 256
        y = a[1] + (a[4] & 1) * 256
        base = ((a[3] & 63) * 2 + (a[4] >> 6 & 1)) * 128
        for j in range(16):
            for k in range(16):
                v = nm.pattern[base + j * 8 + k // 2]
                v = v >> 4 if k % 2 == 0 else v & 15
                xy = (x + k, y + j)
                if v and rect[0] <= xy[0] < rect[2] and rect[1] <= xy[1] < rect[3]:
                    out[xy] = v
    return out


def attrs_of(state, s):
    return list(state[SPATT + 5 * s:SPATT + 5 * s + 5])


# ---------------------------------------------------------------------------------------------
# the differential check at each hook site
# ---------------------------------------------------------------------------------------------

def event(patch, pc, get, R, nm, state, alt, psite, c, truth_on=True, acc=None):
    """-> failures. The Next model and the state page carry on (the build's own state)."""
    from .simpool import machine
    Sim = _rw()
    kind = SITES[pc][1]
    if kind == 'figure':
        stop, sp = pc + 3, R[12]
    else:
        stop, sp = get(R[12]) | get(R[12] + 1) << 8, (R[12] + 2) & 0xFFFF
    fl = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run(so, stop, sp):
        return ['original did not reach the return']
    rect, buf, w, rows = window(get)
    truth = figure_truth(get, R, stop, sp) if kind == 'figure' and truth_on else None
    track = acc is not None     # unit cases start mid-frame: no figure record, no buffer check
    acc = {} if acc is None else acc
    oc = None
    if kind == 'commit':      # the screen the build must show: the original copier fed the clean copy
        oc = _Ov(get, None, {buf + i: get(CLEAN + i) for i in range(w * rows)})
        soc = machine(Sim, oc, list(R), 'oc')
        soc.set_tracer(_NoPorts())
        if not _run(soc, stop, sp):
            return ['original copier from the clean copy did not return']
    cnt0 = state[V_CNT]
    p = _OvP(get, alt, psite, nm, state)
    sp_ = machine(Sim, p, list(R), 'p')
    _bind(nm, sp_)
    speed = nm.nr.get(7, 0)
    t0 = nm.now()
    try:
        ok = _run(sp_, stop, sp)
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]]
    if not ok:
        return ['hook did not reach the return']
    for i in CMP:
        if so.registers[i] != sp_.registers[i]:
            fl.append('register %d at %s: original %02X, patched %02X' % (i, SITES[pc][0], so.registers[i], sp_.registers[i]))
            if i == 15:
                c['R add %s %d' % (SITES[pc][0], (so.registers[i] - sp_.registers[i]) & 0x7F)] += 1
    if p.romw:
        fl.append('hook wrote the ROM')
    if nm.nr.get(7, 0) & 3 != speed & 3:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    if nm.nr.get(hwaddr.NR_MMU0) != 0xFF:
        fl.append('slot 0 not given back')
    top = sp_.registers[12]
    inscr = lambda a: kind == 'commit' and hwaddr.SCREEN <= a < hwaddr.SCREEN + hwaddr.SCREEN_SIZE
    for ad in set(o.ov) | set(p.ov):
        if _dead(ad, top) or inscr(ad):
            continue
        vo, vp = o.ov.get(ad, get(ad)), p.ov.get(ad, get(ad))
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (ad, vo, vp))
            break
    c['events ' + kind] += 1
    c['T original ' + kind] += so.registers[25] - R[25]
    c['T patched ' + kind] += int(nm.now() - t0)
    if kind == 'figure':
        cnt1 = state[V_CNT]
        c['sprites made'] += cnt1 - cnt0
        if truth is not None:
            got = sprite_pixels(nm, [attrs_of(state, s) for s in range(cnt0, cnt1)], rect)
            acc.setdefault('figpix', set()).update(truth)
            c['figures checked'] += 1
            c['figure pixels compared'] += len(truth)
            fa, cells = figure_attr(get, truth)
            col = (None,) + ink_paper(fa)
            want = {xy: col[v] for xy, v in truth.items()}
            c['figure colours checked'] += 1
            if len(cells) > 1:
                c['figures over several colours (most common taken)'] += 1
                c['figure pixels outside their cell colour'] += sum(n for a, n in cells.items() if a != fa)
            if set(got) != set(truth):
                miss = sorted(set(truth) - set(got))[:3]
                extra = sorted(set(got) - set(truth))[:3]
                fl.append('figure pixels differ: %d truth, %d sprite; missing %s extra %s' % (len(truth), len(got), miss, extra))
            elif got != want:
                bad = [(xy, want[xy], got[xy]) for xy in sorted(want) if got[xy] != want[xy]][:3]
                fl.append('figure colour differs: cell %02X, %d pixels; (xy, want, got) %s' % (
                    fa, sum(1 for xy in want if got[xy] != want[xy]), bad))
    else:
        if kind == 'commit':
            for ad in set(oc.ov) | set(p.ov):
                if inscr(ad) and oc[ad] != p[ad]:
                    fl.append('screen %04X: clean-copy copier %02X, patched %02X' % (ad, oc[ad], p[ad]))
                    break
            figpix = acc.pop('figpix', set())
            for xy in {((x - 32) >> 3, (y - 32) >> 3) for x, y in figpix}:
                ad = hwaddr.ATTR + 32 * xy[1] + xy[0]
                c['visible colour cells checked'] += 1
                if p[ad] != o[ad]:
                    c['visible colour cells holding a figure colour'] += 1
                    fl.append('colour cell %04X: original %02X, patched %02X' % (ad, o[ad], p[ad]))
            lost = 0
            for i in range(w * rows):
                d = get(buf + i) ^ get(CLEAN + i)
                for b in range(8):
                    if d >> (7 - b) & 1 and (rect[0] + (i % w) * 8 + b, rect[1] + i // w) not in figpix:
                        lost += 1
            c['buffer pixels no figure drew'] += lost
            if lost and buf == WORKBUF and track:
                fl.append('buffer holds %d pixels no figure drew (they would be lost)' % lost)
        shown = sum(1 for a in nm.attrs if a[3] & 0x80)
        want = state[V_PREV]
        c['max sprites shown'] = max(c['max sprites shown'], shown)
        c[kind + 's checked'] += 1
        if shown != want:
            fl.append('%s: %d sprites visible, %d made' % (kind, shown, want))
        if kind == 'room' and shown:
            fl.append('room: sprites left visible')
    return fl


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (the original); at every site the original and the patched code from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = collections.defaultdict(list)
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    nm, state = setup_machine(patch)
    st = {'frame': 0}
    acc = {}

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
        if collect and len(states[pc]) < collect:
            states[pc].append((list(R), bytes(m[0:65536])))
        for f in event(patch, pc, m.__getitem__, R, nm, state, alt, psite, c, True, acc):
            fail(f.split(':')[0][:60], (pc, f[:200]))

    n, err = rzx.trace(rzx_path, set(SITES), on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    c['drops'] = state[V_DROP]
    if err:
        fail('replay desynchronised', (err[:80],))
    return c, ex, states


# ---------------------------------------------------------------------------------------------
# unit cases (hide-type hooks with sprites shown) and negative controls
# ---------------------------------------------------------------------------------------------

def unit_tests(patch, states):
    """Room show and screen clear from captured states with 64 sprites shown: every sprite hidden after."""
    u = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    for pc in (ROOM, CLS, COPIER):
        for R, mem in states.get(pc, [])[:2]:
            nm, state = setup_machine(patch)
            for s in range(64):
                nm.attrs[s] = [40, 40, 0x10, 0xC0, 0x80]
            state[V_PREV] = 64
            fl = event(patch, pc, mem.__getitem__, list(R), nm, state, alt, psite, collections.Counter(), False)
            shown = sum(1 for a in nm.attrs if a[3] & 0x80)
            ok = not fl and shown == 0
            u['%s with 64 sprites shown %s' % (SITES[pc][1], 'ok' if ok else 'FAIL!')] += 1
    import random
    rnd = random.Random(1987)
    pick = [0x00, 0x40, 0x28, 0x30, 0xB8, 0x1F, 0x68, 0x47, 0x0E, 0x38]
    for pc in (FIG1, FIG2, FIG3):
        for R, mem in states.get(pc, [])[:4]:
            for k in range(6):      # random colour cells (black, bright, flash, mixed) under the figure: the colour rule
                m = bytearray(mem)
                for a in range(hwaddr.ATTR, hwaddr.ATTR + hwaddr.ATTR_SIZE):
                    m[a] = rnd.choice(pick) if k < 5 else (0x28 if a & 1 else 0x30)
                nm, state = setup_machine(patch)
                c = collections.Counter()
                fl = event(patch, pc, m.__getitem__, list(R), nm, state, alt, psite, c, True)
                ok = not fl and c['figure colours checked'] == 1
                u['figure colour, random cells %s' % ('ok' if ok else 'FAIL!')] += 1
                u['figure colour, several cells'] += c['figures over several colours (most common taken)']
    return u


def _broken(patch, what):
    import copy
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    syms = {k: int(v, 16) for k, v in h['syms'].items()}
    b = bytearray(bytes.fromhex(h['rom']))
    sym = {'figures not made': 'neg_fig', 'copier source wrong': 'neg_copy', 'commit shows nothing': 'neg_commit',
           'room leaves the sprites': 'neg_room', 'colour not read': 'fig_make.neg_colour', 'colour mode not taken': 'colour.neg_mode'}[what]
    if syms[sym] < 0x1000:              # state page code (offset = address)
        pg = bytearray(bytes.fromhex(h['page']))
        pg[syms[sym]:syms[sym] + 3] = b'\x00\x00\x00'
        h['page'] = pg.hex().upper()
    else:
        o = syms[sym] - ROM_ORG
        b[o:o + 3] = b'\x00\x00\x00'
        h['rom'] = b.hex().upper()
    return Patch(prof=prof, colours=patch.colours)


NEGATIVES = ('figures not made', 'copier source wrong', 'commit shows nothing', 'room leaves the sprites', 'colour not read',
             'colour mode not taken')


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=4)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['figures checked'] or not c['commits checked']:
        fails['no figure or commit reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    say('Colour    : %d figure colours checked per frame (the cell under the figure at that moment), %d over several '
        'colour cells (most common taken, %d pixels outside their own cell colour); visible colour cells: %d checked, %d '
        'holding a figure colour, original 0 (figures paint no colour cells)' % (
            c['figure colours checked'], c['figures over several colours (most common taken)'],
            c['figure pixels outside their cell colour'], c['visible colour cells checked'],
            c['visible colour cells holding a figure colour']))
    if first:
        from . import visiblecheck
        visiblecheck.report(runchecks.RUN, 'screen attribute bytes under every figure pixel after each window copy, '
                            'build against original', c['visible colour cells checked'],
                            c['visible colour cells holding a figure colour'], 0,
                            'figures paint no colour cells in the original: the plotter 0xB0A8 writes the pixel buffer only and '
                            'every cell keeps the room map colour (0xE700); a figure shows in the ink and paper of its cell')
        missed, unreached = [], []
        for nname, q in negative_patches(patch):
            cq = verify(q, r, stop=min(quick or 1500, 1500))[0]
            uq = unit_tests(q, states)
            if not ({k for k, v in cq.items() if k.endswith('!')} or any(k.endswith('FAIL!') for k in uq)):
                missed.append(nname)
        outcome = {nm: nm not in missed for nm in NEGATIVES}
        runchecks.negatives(runchecks.RUN, outcome)
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught' % (len(NEGATIVES) - len(missed), len(NEGATIVES)))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    say('Verify    : %s  %d frames, %d figures (%d pixels), %d sprites made, %d commits, %d room clears, max %d sprites, '
        '%d left out, time patched/original figure %d/%d T -> %s' % (
            os.path.basename(r), c['frames'], c['figures checked'], c['figure pixels compared'], c['sprites made'],
            c['commits checked'], c['rooms checked'], c['max sprites shown'], c['drops'], c['T patched figure'],
            c['T original figure'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : ranarama (figures as sprites made at the three figure calls, shown after the window copy)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
