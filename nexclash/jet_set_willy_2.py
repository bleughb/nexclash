"""Jet Set Willy II (48K) - engine 'jet_set_willy_2': guardians, arrows and Willy as hardware sprites over the game's own
XOR plots and back buffer (overlay). Facts and decisions: games/jet_set_willy_2.md; hooks: asm/jet_set_willy_2_hooks.asm;
sites: docs/sites/jet_set_willy_2.json.

The game XORs 16 x 16 images into a back buffer (the pixel collision test reads it) and copies the buffer to the ULA once an
update. The draw and erase calls note each figure in a shadow table; the call of the copier commits the table to the sprites
after the copy (a figure whose old image was erased and not drawn again is hidden). The five attribute stores of the figures'
colour paint are NOPs: the scenery cells keep their colours, the colour is the sprite's.
Stage B1: sites, hooks, build and the differential check at the draw call; the other hooks are run by the same check.
"""
import collections
import hashlib
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable
from .detectors import is_jet_set_willy_2      # noqa: F401  (the registry's detector)

T = sitetable.load('jet_set_willy_2')
S = T.site
DRAW, ERASE, WERASE, WPLOT = S('local.guardian.draw.call'), S('local.guardian.erase.call'), S('local.willy.erase.call'), S('local.willy.plot')
COPY, ROOM, CLEAR = S('local.main.copier.call'), S('local.room.ldir'), S('screen.clear')
PLOTTER, COPIER = S('plotter.entry'), S('copier.entry')
STORES = (S('attr.writer'), S('attr.writer') + 2, S('local.attr.writer.last'), S('local.attr.writer.last') + 2,
          S('local.attr.writer.willy'))
CODE, DATA = S('scratch.area'), S('local.scratch.data')
FIG_TABLE, FIG_SIZE, EXTRA, BLANK = S('figure.table'), S('figure.size'), S('local.figure.extra'), S('local.gfx.blank')
VCOL, VCLR = S('local.var.column'), S('local.var.colour')
CODE_SIZE = 0x320                       # not-address: the bytes of scratch.area (0x70AD-0x73CC)
TAB_SIZE = 0x1D5                        # not-address: the tables (0xFD00-0xFED4)
TAB = DATA + 0x7C                      # = KLO of the hooks source (256-aligned)
ROM = hwaddr.BANK_SIZE
NSPR, ESIZE, WILLY_I = 10, 8, 9         # not-address: sprites, bytes of a shadow entry, Willy's entry
SHADOW = TAB + 0x180                    # = SHADOW of the hooks source
CMP = hooklib.CMP_R                     # every register, R included: the hooks keep R
DEAD = 96                               # stack bytes below SP a hook may leave different
# kind: (resume pcs, name, symbol)
SITE_KINDS = {DRAW: ((PLOTTER,), 'gdraw', 'e_gdraw'), ERASE: ((PLOTTER, ERASE + 3), 'gerase', 'e_gerase'),
              WERASE: ((PLOTTER,), 'werase', 'e_werase'), WPLOT: ((WPLOT + 3,), 'wdraw', 'e_wdraw'),
              COPY: ((COPY + 3,), 'copier', 'e_copier'), ROOM: ((ROOM + 3,), 'room', 'e_room'),
              CLEAR: ((CLEAR + 4,), 'clear', 'e_clear')}
NEW_LEN = {DRAW: 3, ERASE: 3, WERASE: 3, WPLOT: 3, COPY: 3, ROOM: 3, CLEAR: 4}
INTERIORS = {a + k: a for a, n in NEW_LEN.items() for k in range(1, n)}
COLOURS = {0: (0x1C, 'bright green (guardians painted 0x44)'), 1: (0x1F, 'bright cyan (painted 0x45)'),
           2: (0xFC, 'bright yellow (painted 0x46)'), 3: (0xFF, 'bright white (the other guardians and Willy)')}
COLOUR_NOTE = ('one colour per figure type, sprite palette blocks 0-3: guardians keep the ink they were painted with '
               '(green, cyan, yellow), guardians drawn with colour byte 0x07 or 0x00 and Willy bright white')


def load_profile():
    return enginekit.load_profile('jet_set_willy_2')


class Patch:
    name = 'Jet Set Willy II figures -> hardware sprites over the XOR plots and back buffer (RAM hole hooks, no alt ROM)'
    hook_page_data = b''
    uses_printer_buffer = False

    def __init__(self, prof=None, hooks=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.hooks = bytes.fromhex(h['hooks']) if hooks is None else hooks
        self.tab = bytes.fromhex(h['tab'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.extra_banks = {}
        self.altrom = None
        self.slot1 = None
        self.tail_addr = None
        self.sites = []
        self.omit = set()                           # site kinds left unpatched (the negative controls)

    def new_sites(self):
        """[(address, new bytes)] of every patched site (no snapshot needed)."""
        out = []
        for a, (_r, kind, sym) in SITE_KINDS.items():
            if kind in self.omit:
                continue
            op = 0xCC if a == ERASE else 0xCD if a in (DRAW, WERASE, COPY) else 0xC3
            code = bytes([op]) + self.syms[sym].to_bytes(2, 'little')
            if a == CLEAR:
                code += b'\x00'                     # XOR A / LD HL,nn are 4 bytes: JP and a NOP the hook never runs
            out.append((a, code))
        if 'paint' not in self.omit:
            out += [(a, b'\x00') for a in STORES]   # LD (HL),A / LD (DE),A -> NOP
        return out

    def psite(self):
        """{address: byte} of the patched game's code: the sites (the hooks live in the Next state)."""
        return {a + k: v for a, new in self.new_sites() for k, v in enumerate(new)}

    def apply(self, snap):
        if not is_jet_set_willy_2(snap):
            raise ValueError('Not the supported Jet Set Willy II snapshot')
        if len(self.hooks) > CODE_SIZE or len(self.tab) != TAB_SIZE:
            raise ValueError('hooks are %d bytes (scratch.area holds %d), tables %d' % (len(self.hooks), CODE_SIZE, len(self.tab)))
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        sites = []
        for a, new in self.new_sites():
            old = sitetable.read(snap, a, len(new))
            if len(new) == 1 and old not in (b'\x77', b'\x12'):
                raise ValueError('paint store %04X is %s, expected LD (HL),A / LD (DE),A' % (a, old.hex()))
            sites.append((a, old, new))
            ram[a - ROM:a - ROM + len(new)] = new
        self.sites = sites
        ram[CODE - ROM:CODE - ROM + len(self.hooks)] = self.hooks
        ram[TAB - ROM:TAB - ROM + len(self.tab)] = self.tab
        n = hwaddr.BANK_SIZE
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.tail_place = None


def build(source, destination):
    from . import z80tonex as zt
    p = Patch()
    zt.convert(str(source), str(destination), patch=p, quiet=True)
    return p


# ---------------------------------------------------------------------------------------------------------------
# The Next side and the independent model
# ---------------------------------------------------------------------------------------------------------------

class NextState:
    def __init__(self, hooks=b'', tab=b''):
        self.nr = {7: 0, 0x15: 1}
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.patp = 0
        self.ports = []
        self.sel = 0
        self.hm = bytearray(65536)                  # the hooks' bytes: code, tables, shadow table, flags
        self.hm[CODE:CODE + len(hooks)] = hooks
        self.hm[TAB:TAB + len(tab)] = tab

    def copy(self):
        q = NextState()
        q.nr, q.attr, q.pat = dict(self.nr), [list(a) for a in self.attr], bytearray(self.pat)
        q.patp, q.sel, q.hm = self.patp, self.sel, bytearray(self.hm)
        return q

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % hwaddr.BANK_SIZE] = val
            self.patp += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
            self.nr[0x34] = val & 0x7F
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80) and bool(self.nr.get(0x15, 0) & 1)

    def shown(self):
        return [i for i in range(128) if self.visible(i)]

    def pixels(self, i, problems=None):
        """{(x, y): palette block} of sprite i's ink in ULA coordinates, clipped to the screen and the play area."""
        out = {}
        a0, a1, a2, a3, a4 = self.attr[i]
        if not self.visible(i):
            return out
        if not (a3 & 0x40 and a4 & 0x80):
            if problems is not None:
                problems.append('sprite %d is not a 4-bit sprite' % i)
            return out
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            for k in range(8):
                b = self.pat[base + j * 8 + k]
                for n, v in ((0, b >> 4), (1, b & 15)):
                    if v:
                        if v != 1 and problems is not None:
                            problems.append('sprite %d pixel index %d' % (i, v))
                        if 0 <= y + j < 128 and 0 <= x + 2 * k + n < 256:     # the clip window: rows 0-127
                            out[(x + 2 * k + n, y + j)] = a2 >> 4
        return out

    def entry(self, i):
        return list(self.hm[SHADOW + i * ESIZE:SHADOW + i * ESIZE + 7])


def image_pixels(get, src, x, y):
    """The ink of the 16 x 16 image at src (16 rows x 2 bytes) placed at (x, y), clipped to the play area."""
    out = set()
    for r in range(16):
        for k in range(2):
            b = get(src + 2 * r + k)
            for n in range(8):
                if b >> (7 - n) & 1 and 0 <= y + r < 128 and 0 <= x + 8 * k + n < 256:
                    out.add((x + 8 * k + n, y + r))
    return out


def expected_guardian(get, iy):
    """The shadow entry the draw call must leave, from the game's own record (independent of the hook's code):
    -> (index, [flag, X, Y, attribute 2, source low, source high])."""
    i = 8 if iy == EXTRA else (iy - FIG_TABLE) // FIG_SIZE
    col, y2, clr = get(iy + 15), get(iy + 13), get(iy + 16) & 0x7F
    src = get(iy + 11) | get(iy + 12) << 8
    X = col * 8 + 32
    blk = clr - 0x44 if 0x44 <= clr <= 0x46 else 3
    return i, [0 if src == BLANK else 1, X & 255, (y2 // 2 + 32) & 255, (blk << 4) | (X >> 8), src & 255, src >> 8]


# ---------------------------------------------------------------------------------------------------------------
# One event: original and patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------------------------

def _hookmem(a, n_code=0, n_tab=0):
    return CODE <= a < CODE + CODE_SIZE or TAB <= a < TAB + TAB_SIZE


class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get = get
        self.ov = {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= ROM:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: site bytes patched, the hooks' bytes (code, tables, shadow table) from the Next state."""

    def __init__(self, get, psite, ns):
        _Ov.__init__(self, get)
        self.psite, self.ns, self.romw = psite, ns, 0

    def __getitem__(self, a):
        if _hookmem(a):
            return self.ns.hm[a]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < ROM:
            self.romw += 1
        elif _hookmem(a):
            self.ns.hm[a] = v
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:    # NextReg read: NR 7 reads back the programmed speed
            return self.ns.nr.get(self.ns.sel, 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _run(sim, stops, limit=600000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] not in stops:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def event(patch, pc, get, R, ns, psite):
    """The original from the site to the resume point, and the patched code to the same point, from the same state.
    -> (failures, hook T minus the original's)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stops = set(SITE_KINDS[pc][0])
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stops):
        fl.append('original did not reach the resume point')
    p = _OvP(get, psite, ns)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    speed = ns.nr.get(7, 0)
    try:
        reached = _run(sp, stops)
    except Exception as x:                     # a broken hook running away (a negative control)
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, 0
    if not reached:
        fl.append('hook did not reach the resume point')
        return fl, 0
    if so.registers[24] != sp.registers[24]:
        fl.append('resume points differ: original %04X, patched %04X' % (so.registers[24], sp.registers[24]))
        return fl, 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            if i == hooklib.R:
                fl.append('R: add %s to the hook\'s delta' % hooklib.r_check(so.registers[i], sp.registers[i]))
            else:
                fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr.get(7, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(7, 0)))
    if ports != ns.ports[n0:] and SITE_KINDS[pc][1] not in ('copier', 'room', 'clear'):
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[n0:][:3]))
    del ns.ports[n0:]
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        vo = o.ov.get(a, get(a))
        vp = p.ov.get(a, get(a))
        if top - DEAD <= a < top and (a in p.ov or a in o.ov):     # dead stack below the live SP
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    return fl, sp.registers[25] - so.registers[25]


# ---------------------------------------------------------------------------------------------------------------
# Verify: the recording, an event at every hook site (stage B1: registers, memory, shadow entry, sprite pixels at the commit)
# ---------------------------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, every=1, progress=None, collect=0):
    """Replay the RZX on the original; at every site the original and the patched code run from the same state and are
    compared (registers incl. R, memory, port writes); the draw call's shadow entry against the game's own record; at the
    commit each flagged entry's sprite pixels against the image's ink. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    psite = patch.psite()
    SITE = set(SITE_KINDS)
    INTER = set(INTERIORS)
    cnt = collections.Counter()
    states = []

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.reset()

        def reset(h):
            h.ns = NextState(patch.hooks, patch.tab)

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            h.reset()
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress and n % 1000 == 0:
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
                h.fail('game wrote a patch site', (a,))
            if _hookmem(a):
                c['game wrote the hooks RAM (title text area)!'] += 1

        def before(h, pc):
            if pc in SITE:
                kind = SITE_KINDS[pc][1]
                g = h.get
                R = h.R
                cnt[pc] += 1
                if kind == 'gerase' and R[1] & 0x40 == 0:       # CALL Z not taken: the hook is not entered
                    c['erase call not taken'] += 1
                    return
                c[kind] += 1
                want = None
                if kind == 'gdraw':
                    iy = R[10] << 8 | R[11]
                    if iy != EXTRA and ((iy - FIG_TABLE) % FIG_SIZE or not 0 <= iy - FIG_TABLE < FIG_SIZE * 8):
                        h.fail('draw for a record outside the table', (iy,))
                    else:
                        want = expected_guardian(g, iy)
                if collect and len(states) < collect and c[kind] in (1, 50, 2000):
                    states.append((list(R), bytes(g(a) for a in range(65536)), h.ns.copy()))
                shadow = [h.ns.entry(i) for i in range(NSPR)] if kind == 'copier' else None
                fl, t = event(patch, pc, g, R, h.ns, psite)
                c['hook T (28 MHz, patched minus original)'] += t
                c['hook T %s' % kind] += t
                for k in fl:
                    h.fail('%s: %s' % (kind, k))
                if want is not None:
                    i, ent = want
                    got = h.ns.entry(i)
                    if [got[0], got[1], got[2], got[3], got[5], got[6]] != ent:
                        h.fail('gdraw entry', (got, ent))
                    else:
                        c['shadow entries checked'] += 1
                elif kind == 'wdraw':
                    got = h.ns.entry(WILLY_I)
                    src = R[4] << 8 | R[5]
                    X = g(VCOL) * 8 + 32
                    ent = [1, X & 255, ((R[9] >> 1) + 32) & 255, 0x30 | (X >> 8), src & 255, src >> 8]
                    if [got[0], got[1], got[2], got[3], got[5], got[6]] != ent:
                        h.fail('wdraw entry', (got, ent))
                    else:
                        c['shadow entries checked'] += 1
                elif kind in ('gerase', 'werase'):
                    i = WILLY_I if kind == 'werase' else expected_guardian(g, R[10] << 8 | R[11])[0]
                    if h.ns.entry(i)[0] != 0:
                        h.fail('%s flag not cleared' % kind)
                elif kind in ('room', 'clear'):
                    if any(h.ns.entry(i)[0] for i in range(NSPR)) or h.ns.shown():
                        h.fail('%s: a figure is still shown' % kind)
                elif kind == 'copier':
                    h.commit_check(shadow)

        def commit_check(h, shadow):
            ns = h.ns
            prob = []
            for i, ent in enumerate(shadow):
                if not ent[0]:
                    if ns.visible(i):
                        h.fail('hidden entry %d is shown' % i)
                    continue
                src = ent[5] | ent[6] << 8
                x, y = ent[1] + (ent[3] & 1) * 256 - 32, ent[2] - 32
                truth = image_pixels(h.get, src, x, y)
                got = ns.pixels(i, prob)
                c['sprite pixels compared'] += len(truth)
                c['figures on show'] += 1
                if set(got) != truth:
                    h.fail('sprite %d != image' % i, (sorted(truth - set(got))[:3], sorted(set(got) - truth)[:3]))
                elif got and set(got.values()) != {ent[3] >> 4}:
                    h.fail('sprite %d colour' % i, (sorted(set(got.values())), ent[3] >> 4))
            for i in range(128):
                if i >= NSPR and ns.visible(i):
                    h.fail('sprite %d shown' % i)
            for k in prob[:3]:
                h.fail('sprite format', (k,))
            c['most sprites on show'] = max(c['most sprites on show'], len(ns.shown()))
            c['commit checks'] += 1

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    for a in INTER:
        if cnt[a]:
            c['jump into a patched instruction (%04X)!' % a] += 1
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------------------------
# Unit tests and negative controls: stage B2
# ---------------------------------------------------------------------------------------------------------------

def unit_tests(patch, states, neg=True, per=1):
    return collections.Counter()


def negative_patches(patch):
    return []


# ---------------------------------------------------------------------------------------------------------------
# The whole run
# ---------------------------------------------------------------------------------------------------------------

def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : jet_set_willy_2 (guardians, arrows and Willy as sprites over the game\'s own XOR plots; colour paint skipped)')
    plain = os.path.join(str(out), name + '.nex')
    conv = zt.convert(str(z80), plain, None, True, quiet=True)
    bad = check(plain, str(z80), None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(str(out), name + '_sprites.nex')
    conv = zt.convert(str(z80), spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, str(z80), patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s  (tail 0x%04X)' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200], conv[1]))
    ok = not bad and not bad2
    say('Colours   : %s' % COLOUR_NOTE)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['commit checks'] or not c['sprite pixels compared']:
            fails['no figure sprite compared: nothing verified'] = 1
        u = unit_tests(patch, states)
        negs = negative_patches(patch)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        ok = ok and not fails
        say('Unit      : not built yet (stage B2); negative controls: %d built' % len(negs))
        say('Verify    : %s  %d frames, %d segments, %d draws, %d erases, %d Willy draws, %d commits, %d shadow entries checked, '
            '%d sprite pixels, most sprites %d, hook time %.1f T per site (28 MHz) -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['gdraw'], c['gerase'] + c['werase'], c['wdraw'],
                c['copier'], c['shadow entries checked'], c['sprite pixels compared'], c['most sprites on show'],
                c['hook T (28 MHz, patched minus original)'] / max(1, sum(c[k] for k in ('gdraw', 'gerase', 'werase', 'wdraw', 'copier', 'room', 'clear'))),
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in sorted(c.items()):
            if not k.endswith('!') and k not in ('frames', 'segments') and not k.startswith('hook T'):
                say('            %s: %s' % (k, v))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    runchecks.negatives(runchecks.RUN, {}, why='stage B1: the negative controls are built in stage B2')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
