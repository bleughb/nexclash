"""Mikie (Imagine, 1985, 48K) - engine 'mikie': the moving figures as hardware sprites over the unchanged screen.
Facts and design: games/mikie.md; hooks: asm/mikie_hooks.asm; the game's places: docs/sites/mikie.json ("register": true;
no game address stands in this module).

Both figure plotters run as they are, so every screen byte stays the original's. At each plotter's exit the hook reads
the figure's box back (screen AND NOT the clean scenery copy: the plotters OR the scenery in again) and shows it as
2 x 2 16 x 16 4-bit sprites in one colour, the ink most of those pixels show at that moment. Each object record has a
slot of 4 sprites (records of the main table: slots 0-6; of the second table: 7-15), patterns double-buffered. The
erase hides its record's sprites, the room reveal hides every sprite. Stubs in the printer buffer, work in the stub
bank's upper page at slot 0 with interrupts off; R is kept (the column code tests R bit 7).

The verifier replays the recording on the ORIGINAL game. At every hook site it runs the original and the patched code
from the same state to the same return point and compares registers (R included), memory and the sprite layer with a
model built from the original's memory.
"""
import collections
import copy
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable

ENGINE = 'mikie'
T = sitetable.load(ENGINE)
S = T.site
EXIT1, EXIT2 = S('plotter.exit'), S('local.plotter2.exit')
ERASE, REVEAL, CLEAR = S('copier.entry'), S('screen.clear'), S('local.screen.wipe')
TICK = S('local.frame.tick')
STALE = 16                      # not-address: the hooks' STALE (ticks without a plot before a slot is hidden)
LASTF, SHOWN = 0x1E10, 0x1E20   # not-address: the hook page's per-slot tables (asm LASTF, SHOWN)
STUBS, COLUMN, SPSAVE = S('scratch.area'), S('local.plotter.column'), S('local.sp.save')
TABLE1, TABLE2, SCENERY = S('figure.table'), S('local.figure2.table'), S('local.scenery.copy')
RAM = hwaddr.BANK_SIZE
PAGE = 21                       # not-address: z80tonex.STUB_PAGE_HI (hook_page_data), slot 0 inside the hooks
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
SCN_XOR = (hwaddr.SCREEN ^ SCENERY) >> 8
NREC1, STRIDE1, NREC2, STRIDE2, SLOT2 = 7, 11, 9, 8, 7     # not-address: record counts, sizes, first slot of table 2
BOX1, BOX2 = (32, 3), (32, 3)   # not-address: (rows, byte columns) of each plotter's box
NSLOT = 16                      # not-address
COLOURS = [0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
CMP = hooklib.CMP_R             # every register, R included (A1: exec.game_reads_r true), not T / MEMPTR
# addr: (stub symbol, kind, displaced bytes, return point offset)
SITES = {EXIT1: ('s_plot', 'plot', 4, 4), EXIT2: ('s_plot2', 'plot2', 4, 4), ERASE: ('s_erase', 'erase', 3, 3),
         REVEAL: ('s_reveal', 'reveal', 4, 4), CLEAR: ('s_clear', 'clear', 3, 3)}
INTERIORS = tuple(a + k for a, v in SITES.items() for k in range(1, v[2]))
STACK_SLACK = 64                # not-address: stack bytes below the final SP a hook may leave different
LIMIT = 2000000                 # not-address: instructions of one hooked call


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_mikie(snap):
    return T.accepts(snap)


def _view(ram):
    class View:
        machine = '48K'
        memory = bytes(RAM) + bytes(ram)
    return View


class Patch:
    name = 'Mikie: the figures -> hardware sprites over the unchanged screen (printer-buffer stubs, hook page at slot 0)'

    def __init__(self, prof=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stub_code = bytes.fromhex(h['stubs'])
        self.page_code = bytes.fromhex(h['page'])
        if len(self.page_code) > 0x1C00:
            raise ValueError('hook page code reaches its work areas')
        if len(self.stub_code) > len(T.expected('scratch.area')):
            raise ValueError('stubs longer than the scratch area of the sites table')
        self.stub_extra = bytes.fromhex(h['setup'])
        if self.stub_extra[-15:] != bytes(COLOURS):
            raise ValueError("the hooks' colour table is not COLOURS")
        self.setup_call = SETUP_ORG
        self.hook_page_data = self.page_code + bytes(0x2000 - len(self.page_code))
        self.uses_printer_buffer = True         # the stubs live there
        self.keep_printer_buffer = True         # NEXLOAD clears 0x5B00-0x5BFF; the stub puts the snapshot's bytes back
        self.tail_addr = None
        jp = lambda t, n: b'\xC3' + t.to_bytes(2, 'little') + bytes(n - 3)
        self.sites = [(a, T.expected(_name(a))[:n], jp(self.syms[sym], n)) for a, (sym, kind, n, r) in SITES.items()]
        self.sites.append((STUBS, T.expected('scratch.area')[:len(self.stub_code)], self.stub_code))
        self.extra_banks = {}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Mikie patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_view(ram))
        if bad:
            raise ValueError('not the Mikie dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected bytes at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])


def _name(addr):
    return {EXIT1: 'plotter.exit', EXIT2: 'local.plotter2.exit', ERASE: 'copier.entry', REVEAL: 'screen.clear',
            CLEAR: 'local.screen.wipe'}[addr]


def build(z80, out, name, say=print, patch=None):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, None, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    bad += check(plain, z80, None, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = patch or Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    bad2 += check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


# ---- machines for one hook event ----------------------------------------------------------------------------------------

class _O:
    """The original: an overlay over the live memory; writes below 0x4000 counted and dropped."""

    def __init__(s, get):
        s.get, s.ov, s.romw = get, {}, 0

    def __getitem__(s, a):
        v = s.ov.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if a < hwaddr.SCREEN:
            s.romw += 1
        else:
            s.ov[a] = v

    def __len__(s):
        return 65536


class _P(_O):
    """The patched build: the patched sites and stubs; slot 0 = the hook page while NR 0x50 selects it."""

    def __init__(s, get, psite, nm, page):
        _O.__init__(s, get)
        s.psite, s.nm, s.page = psite, nm, page

    def __getitem__(s, a):
        if a < 0x2000 and s.nm.nr.get(hwaddr.NR_MMU0) == PAGE:
            return s.page[a]
        v = s.ov.get(a)
        if v is not None:
            return v
        v = s.psite.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if a < 0x2000 and s.nm.nr.get(hwaddr.NR_MMU0) == PAGE:
            s.page[a] = v
        else:
            _O.__setitem__(s, a, v)


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _rw():
    from .sk import rw_simulator
    return rw_simulator()


def _nm():
    from skoolkit.simulator import Simulator
    nm = hooklib.NextModel(Simulator(bytearray(65536), {}), speed=0)
    nm.nr[hwaddr.NR_MMU0] = 0xFF
    return nm


def _bind(nm, sim):
    from .z80n import install
    nm.real = nm.now()
    nm.sim, nm.R = sim, sim.registers
    nm.t_last = sim.registers[25]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


def _run(sim, stop, limit=LIMIT):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def setup_machine(patch):
    """The Next model and the hook page as the setup leaves them (the setup run once)."""
    from skoolkit.simulator import Simulator
    nm = _nm()
    mem = bytearray(65536)
    mem[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
    sp = 0xFFF0                 # not-address: the verifier's own stack for the setup run
    sim = Simulator(mem, {'SP': sp, 'PC': SETUP_ORG})
    mem[sp], mem[sp + 1] = 0xFE, 0xFF
    _bind(nm, sim)
    _run(sim, 0xFFFE, 200000)   # not-address: the return word pushed above
    nm.set_speed(0)
    return nm, bytearray(patch.hook_page_data)


def psites(patch):
    return {a + k: b for a, old, new in patch.sites for k, b in enumerate(new)}


# ---- the model: what the hook must show -------------------------------------------------------------------------------

def _w(get, a):
    return get(a) | get(a + 1) << 8


def _find(base, n, stride, rec, first):
    for k in range(n):
        if base + k * stride == rec:
            return first + k
    return None


def ink_index(a):
    """Attribute -> sprite palette index of its ink (1-7, 8 = black, 9-15 bright)."""
    return (a & 7 | a >> 3 & 8) if a & 7 else 8


def model(get, addr, rows, cols):
    """The box's figure pixels -> ({(x, y)}, colour index, (x0, y0))."""
    pix, cnt = set(), collections.Counter()
    a = addr
    row0 = (a >> 8 & 7) | (a >> 2 & 0x38) | (a >> 5 & 0xC0)
    x0, y0 = 32 + 8 * (a & 31), 32 + row0
    for r in range(rows):
        for k in range(cols):
            b = (a & ~0xFF) | ((a + k) & 0xFF)         # not-address: the column wraps inside its screen row
            v = get(b) & ~get(b ^ (SCN_XOR << 8)) & 255
            if v:
                at = get(hwaddr.ATTR + (b >> 3 & hwaddr.ATTR_SIZE) + (b & 0xFF))   # not-address: third + cell
                for i in range(8):
                    if v >> (7 - i) & 1:
                        pix.add((x0 + 8 * k + i, y0 + r))
                        cnt[ink_index(at)] += 1
        h, l = a >> 8, a & 0xFF
        h += 1
        if not h & 7:
            l += 32
            if l < 256:
                h -= 8
            l &= 255
        a = h << 8 | l
        if h >= hwaddr.ATTR >> 8:
            break
    col = min(cnt, key=lambda c: (-cnt[c], c)) if cnt else 0
    return pix, col, (x0, y0)


def sprite_pixels(nm, sprites):
    out = {}
    for n in sprites:
        a = nm.attrs[n]
        if not a[3] & 0x80:
            continue
        x = a[0] + (a[2] & 1) * 256
        y = a[1] + (a[4] & 1) * 256
        base = ((a[3] & 63) * 2 + (a[4] >> 6 & 1)) * 128
        for j in range(16):
            for k in range(16):
                v = nm.pattern[base + j * 8 + k // 2]
                v = v >> 4 if k % 2 == 0 else v & 15
                if v:
                    out[(x + k, y + j)] = v
    return out


def shown(nm, sprites):
    return [n for n in sprites if nm.attrs[n][3] & 0x80]


# ---- the differential check at one hook site --------------------------------------------------------------------------

def pixel_addr(x, y):
    """Sprite coordinates of a screen pixel -> (screen byte address, bit mask)."""
    x, y = x - 32, y - 32
    return hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3, 0x80 >> (x & 7)


def top_colours(nm, area):
    """The colour index the sprite layer shows at each pixel of `area` (a set of (x, y)): the highest-numbered shown
    sprite with a non-transparent pixel there wins (the Next's default sprite order: a higher number in front)."""
    out = {}
    for n in range(4 * NSLOT):
        a = nm.attrs[n]
        if not a[3] & 0x80:
            continue
        x = a[0] + (a[2] & 1) * 256
        y = a[1] + (a[4] & 1) * 256
        base = ((a[3] & 63) * 2 + (a[4] >> 6 & 1)) * 128
        for (px, py) in area:
            j, k = py - y, px - x
            if 0 <= j < 16 and 0 <= k < 16:
                v = nm.pattern[base + j * 8 + k // 2]
                v = v >> 4 if k % 2 == 0 else v & 15
                if v:
                    out[(px, py)] = v
    return out


def event(patch, pc, get, R, nm, page, psite, c, info=None):
    """-> failures. The Next model and the hook page carry on (the build's own state). info (a dict), if given, gets
    the event's kind, slot and box origin (the verifier's frame checks: lingering sprites, depth)."""
    from .simpool import machine
    Sim = _rw()
    sym, kind, n, roff = SITES[pc]
    stop = pc + roff
    fl = []
    o = _O(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run(so, stop):
        return ['original did not reach the return point']
    if info is not None:
        info['kind'] = kind
    rec = slot = None
    if kind == 'plot':
        rec = _w(get, _w(get, SPSAVE))
        slot = _find(TABLE1, NREC1, STRIDE1, rec, 0)
        box = (_w(get, COLUMN + 1),) + BOX1
    elif kind == 'plot2':
        rec = R[8] << 8 | R[9]
        slot = _find(TABLE2, NREC2, STRIDE2, rec, SLOT2)
        box = (_w(get, rec + 3),) + BOX2
    elif kind == 'erase':
        rec = R[8] << 8 | R[9]
        slot = _find(TABLE1, NREC1, STRIDE1, rec, 0)
    before = {s: bool(shown(nm, range(4 * s, 4 * s + 4))) for s in range(NSLOT)}
    ticks = nm.__dict__.setdefault('mikie_ticks', {})       # the model's tick at each slot's last shown plot
    tick = get(TICK)
    p = _P(get, psite, nm, page)
    sp_ = machine(Sim, p, list(R), 'p')
    _bind(nm, sp_)
    speed = nm.nr.get(7, 0)
    t0 = nm.now()
    try:
        ok = _run(sp_, stop)
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]]
    if not ok:
        return ['hook did not reach the return point']
    for i in CMP:
        if so.registers[i] != sp_.registers[i]:
            fl.append('register %d at %s: original %02X, patched %02X' % (i, sym, so.registers[i], sp_.registers[i]))
            if i == 15:
                c['R add %s %d' % (sym, (so.registers[i] - sp_.registers[i]) & 0x7F)] += 1
    if p.romw:
        fl.append('hook wrote the ROM')
    if nm.nr.get(7, 0) & 3 != speed & 3:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    if nm.nr.get(hwaddr.NR_MMU0) != 0xFF:
        fl.append('slot 0 not given back')
    top = sp_.registers[12]
    for ad in set(o.ov) | set(p.ov):
        if 0 < (top - ad) & 0xFFFF <= STACK_SLACK:
            continue
        vo, vp = o[ad], p[ad]
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (ad, vo, vp))
            break
    c['events ' + kind] += 1
    c['T original ' + kind] += so.registers[25] - R[25]
    c['T patched ' + kind] += int(nm.now() - t0)
    extra = int(nm.now() - t0) - (so.registers[25] - R[25])
    c['T worst extra ' + kind] = max(c['T worst extra ' + kind], extra)
    c['T extra this frame'] += extra       # the verifier's frame end keeps the worst frame and clears it
    if kind in ('plot', 'plot2'):
        if slot is None:
            c['%s records outside the tables (no sprite)' % kind] += 1
            return fl
        want, col, xy = model(get, *box)
        sprites = range(4 * slot, 4 * slot + 4)
        got = sprite_pixels(nm, sprites)
        if info is not None:
            info.update(slot=slot, xy=xy, pixels=len(want))
        c['figures checked'] += 1
        c['figure pixels compared'] += len(want)
        c['sprites made'] += 1 if want else 0
        if set(got) != want:
            fl.append('figure pixels differ: %d model, %d sprite; missing %s extra %s' % (
                len(want), len(got), sorted(want - set(got))[:3], sorted(set(got) - want)[:3]))
        elif any(v != col for v in got.values()):
            fl.append('figure colour differs: model %d, sprite %s' % (col, sorted(set(got.values()))))
        # visible colour cells: each cell of the box holding a figure pixel. The plot must leave its attribute byte the
        # original's (the build changes no colour cell) and every figure pixel must show the figure's colour on top
        # (a later slot's sprite over it, in another colour, counts as a cell still showing a foreign colour)
        if want:
            top = top_colours(nm, want)
            cells = collections.defaultdict(list)
            for q in want:
                a, _ = pixel_addr(*q)
                cells[hwaddr.ATTR + (a >> 3 & hwaddr.ATTR_SIZE) + (a & 0xFF)].append(q)
            for at, ps in cells.items():
                c['visible colour cells checked'] += 1
                if p[at] != o[at] or any(q not in top for q in ps):
                    c['visible colour cells holding a figure colour'] += 1      # the cell's ink shows a figure pixel
                if any(top.get(q, col) != col for q in ps):
                    c['visible cells with a figure pixel under another slot'] += 1
        c['attribute bytes the original plot wrote'] += sum(1 for a in o.ov if hwaddr.ATTR <= a < hwaddr.ATTR + hwaddr.ATTR_SIZE)
        # the sweep: every other slot shown before the plot and not plotted for STALE ticks is hidden, the rest kept
        if want:
            ticks[slot] = tick
        for s in range(NSLOT):
            if s == slot or not before[s]:
                continue
            stale = s in ticks and (tick - ticks[s]) & 255 >= STALE
            now = bool(shown(nm, range(4 * s, 4 * s + 4)))
            if stale:
                c['stale slots hidden'] += 1
            if now == stale:
                fl.append('sweep: slot %d %s' % (s, 'stale and still shown' if stale else 'hidden while fresh'))
    elif kind == 'clear':
        c['wipes checked'] += 1
        screen = R[6] == hwaddr.SCREEN >> 8
        c['wipes of the pixel area' if screen else 'wipes of the attributes or the scenery copy'] += 1
        after = {s: bool(shown(nm, range(4 * s, 4 * s + 4))) for s in range(NSLOT)}
        if screen and any(after.values()):
            fl.append('wipe: sprites left shown')
        if not screen and after != before:
            fl.append('wipe: sprites changed by a wipe off the pixel area')
        if screen:
            ticks.clear()
    elif kind == 'erase':
        c['erases checked'] += 1
        if info is not None:
            info['slot'] = slot
        if slot is not None and shown(nm, range(4 * slot, 4 * slot + 4)):
            fl.append('erase: the record\'s sprites still shown')
    else:
        c['reveals checked'] += 1
        if shown(nm, range(4 * NSLOT)):
            fl.append('reveal: sprites left shown')
    c['max sprites shown'] = max(c['max sprites shown'], len(shown(nm, range(128))))
    return fl


def verify(patch, rzx_path, stop=None, collect=0, progress=None, watch=None):
    """Replay the RZX (the original); at every site the original and the patched code from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = collections.defaultdict(list)
    psite = psites(patch)
    nm, page = setup_machine(patch)
    st = {'frame': 0}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    shown_px = {}               # slot -> the pixels its sprites show (after its last plot)
    linger = collections.Counter()  # slot -> frames in a row its figure has been gone from the screen
    plots = []                  # this frame's plots in order: (slot, box origin)

    def on_frame_end(sim):
        st['frame'] += 1
        m = sim.memory
        # a lingering sprite: a slot still shown whose figure is no longer on the screen (most of its pixels clear), as
        # after a screen clear no hook sees (title, high-score table, game over)
        for slot, px in shown_px.items():
            if not px:
                continue
            on = sum(1 for p in px if m[pixel_addr(*p)[0]] & pixel_addr(*p)[1])
            c['frame slot checks'] += 1
            if 2 * on < len(px):
                linger[slot] += 1
                c['frames a slot shows a figure gone from the screen (the sweep hides it)'] += 1
                if linger[slot] == STALE + 2:   # the sweep hides a slot after STALE ticks without a plot
                    fail('a sprite shown with its figure gone from the screen', (slot, len(px), on))
            else:
                linger[slot] = 0
        # depth: a later plot overlapping an earlier one is in front in the original (masked draw); the build puts the
        # higher slot in front. Counted, and the visible colour check above catches a wrong colour on top.
        for i in range(len(plots)):
            for j in range(i + 1, len(plots)):
                (si, (xi, yi)), (sj, (xj, yj)) = plots[i], plots[j]
                if si != sj and abs(xi - xj) < 24 and abs(yi - yj) < 32:
                    c['overlapping plot pairs'] += 1
                    if sj < si:
                        c['overlapping pairs: later plot in a lower slot (behind in the build)'] += 1
        c['T extra worst frame'] = max(c['T extra worst frame'], c['T extra this frame'])
        c['T extra this frame'] = 0
        if watch:               # a probe's view of the frame (watch(frame, simulator, Next model, shown, plots))
            watch(st['frame'], sim, nm, shown_px, plots)
        del plots[:]
        if progress and st['frame'] % 500 == 0:
            progress(st['frame'], c)

    def on_pc(pc, sim):
        m = sim.memory
        R = list(sim.registers)
        if collect and len(states[pc]) < collect:
            states[pc].append((list(R), bytes(m[0:65536])))
        info = {}
        for f in event(patch, pc, m.__getitem__, R, nm, page, psite, c, info):
            fail(f.split(':')[0][:60], (pc, f[:200]))
        kind = info.get('kind')
        for s in [s for s in shown_px if not shown(nm, range(4 * s, 4 * s + 4))]:
            del shown_px[s]             # hidden by this hook (erase, wipe, the sweep)
            linger[s] = 0
        if kind in ('plot', 'plot2') and info.get('slot') is not None:
            s = info['slot']
            shown_px[s] = set(sprite_pixels(nm, range(4 * s, 4 * s + 4)))
            if info.get('pixels'):
                plots.append((s, info['xy']))
        elif kind == 'erase' and info.get('slot') is not None:
            shown_px.pop(info['slot'], None)
        elif kind == 'reveal' or (kind == 'clear' and R[6] == hwaddr.SCREEN >> 8):
            shown_px.clear()

    n, err = rzx.trace(rzx_path, set(SITES), on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return c, ex, states


# ---- unit cases and negative controls ---------------------------------------------------------------------------------

def unit_tests(patch, states):
    """Erase and reveal from captured states with every sprite shown (hooklib.hide_cases' rule); plots with every cell
    a different colour (the colour rule), at all four CPU speeds."""
    u = collections.Counter()
    psite = psites(patch)
    wipes = [(R[:2] + [0x17, 0xFF, 0x40, 0x01, 0x40, 0x00] + R[8:], mem) for R, mem in states.get(CLEAR, [])[:1]]
    for pc in (ERASE, REVEAL, CLEAR):
        # the wipe: its recorded calls and one of the pixel area (the wipe's own entry registers: HL 0x4000, DE 0x4001,
        # BC 0x17FF), which the window may not reach
        for R, mem in states.get(pc, [])[:2] + (wipes if pc == CLEAR else []):
            for speed in hooklib.CLOCKS:
                nm, page = setup_machine(patch)
                nm.set_speed(speed)
                for s in range(128):
                    nm.attrs[s] = [40, 40, 0, 0xC0, 0x80]
                fl = event(patch, pc, mem.__getitem__, list(R), nm, page, psite, collections.Counter())
                u['%s with every sprite shown, speed %d %s' % (SITES[pc][1], speed, 'ok' if not fl else 'FAIL!')] += 1
    # the sweep: slot 15 shown, last plotted STALE + 4 ticks ago (hook page and model agree), then a plot: it must go
    for R, mem in states.get(EXIT1, [])[:2]:
        for speed in hooklib.CLOCKS:
            nm, page = setup_machine(patch)
            nm.set_speed(speed)
            old = (mem[TICK] - STALE - 4) & 255
            for s in range(4 * 15, 4 * 15 + 4):
                nm.attrs[s] = [40, 40, 0, 0xC0, 0x80]
            page[LASTF + 15], page[SHOWN + 15] = old, 1
            nm.mikie_ticks = {15: old}
            c = collections.Counter()
            fl = event(patch, EXIT1, mem.__getitem__, list(R), nm, page, psite, c)
            ok = not fl and c['stale slots hidden'] == 1 and not shown(nm, range(60, 64))
            u['plot with a stale slot shown, speed %d %s' % (speed, 'ok' if ok else 'FAIL!')] += 1
    for pc in (EXIT1, EXIT2):
        for R, mem in states.get(pc, [])[:2]:
            for speed in hooklib.CLOCKS:
                m = bytearray(mem)
                for a in range(hwaddr.ATTR, hwaddr.ATTR + hwaddr.ATTR_SIZE):
                    m[a] = (a * 7 + speed) & 0x7F
                nm, page = setup_machine(patch)
                nm.set_speed(speed)
                c = collections.Counter()
                fl = event(patch, pc, m.__getitem__, list(R), nm, page, psite, c)
                u['%s, mixed colour cells, speed %d %s' % (SITES[pc][1], speed, 'ok' if not fl else 'FAIL!')] += 1
    return u


NEGATIVES = {'figure not made': 'neg_plot', 'second figure not made': 'neg_plot2', 'erase leaves the sprites': 'neg_erase',
             'reveal leaves the sprites': 'neg_reveal', 'colour not chosen': 'neg_colour',
             'stale sprites left shown': 'neg_sweep', 'wipe leaves the sprites': 'neg_clear'}


REACH = {'figure not made': 'events plot', 'second figure not made': 'events plot2', 'erase leaves the sprites': 'erases checked',
         'reveal leaves the sprites': 'reveals checked', 'colour not chosen': 'figures checked',
         'stale sprites left shown': 'stale slots hidden', 'wipe leaves the sprites': 'wipes of the pixel area'}
REACH_UNIT = {'figure not made': 'plot,', 'second figure not made': 'plot2,', 'erase leaves the sprites': 'erase ',
              'reveal leaves the sprites': 'reveal ', 'colour not chosen': 'plot',
              'stale sprites left shown': 'stale slot', 'wipe leaves the sprites': 'clear '}


def _broken(patch, what):
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    syms = {k: int(v, 16) for k, v in h['syms'].items()}
    pg = bytearray(bytes.fromhex(h['page']))
    o = syms[NEGATIVES[what]]
    pg[o:o + 3] = b'\x00\x00\x00'
    h['page'] = pg.hex().upper()
    return Patch(prof=prof)


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---- auto --------------------------------------------------------------------------------------------------------------

def seek_states(rzx_path, pcs, n=4):
    """States at the first n calls of each pc over the whole recording (no checks: the original only)."""
    from . import rzx
    states = collections.defaultdict(list)

    def on_pc(pc, sim):
        if len(states[pc]) < n:
            states[pc].append((list(sim.registers), bytes(sim.memory[0:65536])))

    rzx.trace(rzx_path, set(pcs), on_pc)
    return states


def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=4)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    missing = [pc for pc in SITES if not states.get(pc)]
    if missing:                 # a site the window never reaches: its first calls of the whole recording, checked too
        more = seek_states(r, missing)
        psite = psites(patch)
        for pc in missing:
            states[pc] = more.get(pc, [])
            for R, mem in states[pc]:
                nm, page = setup_machine(patch)
                for f in event(patch, pc, mem.__getitem__, list(R), nm, page, psite, c):
                    fails[f.split(':')[0][:60] + ' (beyond the window)!'] = 1
            say('Seek      : %s not reached in the window: %d of its first calls checked from the whole recording'
                % (SITES[pc][0], len(states[pc])))
    if not c['figures checked']:
        fails['no figure reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        from . import visiblecheck
        visiblecheck.report(runchecks.RUN, 'at every plot, each colour cell of the box holding a figure pixel: the build\'s '
                            'attribute byte against the original\'s, and the sprite layer over every figure pixel (a pixel '
                            'with no sprite pixel shows the cell ink)', c['visible colour cells checked'],
                            c['visible colour cells holding a figure colour'], c['attribute bytes the original plot wrote'],
                            '' if c['attribute bytes the original plot wrote'] else
                            'figures paint no colour cells in the original: both plotters write pixel bytes only (0 '
                            'attribute writes over every plot); the only attribute writers are the item effects 0xA369 '
                            'and 0xA3AE, so a figure shows in the ink of the cell it stands on')
        outcome = {}
        for nname, q in negative_patches(patch):
            cq = verify(q, r, stop=min(quick or 1500, 1500))[0]
            uq = unit_tests(q, states)
            caught = any(k.endswith('!') for k in cq) or any(k.endswith('FAIL!') for k in uq)
            reached = cq[REACH[nname]] or any(REACH_UNIT[nname] in k for k in uq)
            outcome[nname] = True if caught else (False if reached else None)
        clean = not fails
        runchecks.negatives(runchecks.RUN, outcome if clean else {k: None for k in outcome},
                            why='' if clean else 'the build itself fails its verify: the controls do not count')
        missed = [k for k, v in outcome.items() if v is False]
        unreached = [k for k, v in outcome.items() if v is None]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught%s%s' % (sum(1 for v in outcome.values() if v), len(outcome),
                                               '; never reached: %s' % ', '.join(unreached) if unreached else '',
                                               '' if clean else ' (not counted: the build fails its own verify)'))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    say('Verify    : %s  %d frames, plots %d / %d, %d figures (%d pixels), %d erases, %d reveals, %d sprites made, max %d '
        'shown, T patched/original plot %d/%d -> %s' % (
            os.path.basename(r), c['frames'], c['events plot'], c['events plot2'], c['figures checked'],
            c['figure pixels compared'], c['erases checked'], c['reveals checked'], c['sprites made'],
            c['max sprites shown'], c['T patched plot'], c['T original plot'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for k, v in sorted(c.items()):
        if k.startswith('R add') or 'outside' in k or k.startswith(('wipes', 'stale', 'visible', 'overlapping', 'attribute')):
            say('            %s: %d' % (k, v))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : mikie (figures as sprites made at both plotters\' exits, hidden at the erase and the room reveal)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
