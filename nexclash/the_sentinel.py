"""The Sentinel (Firebird, 1987, 48K) - engine 'the_sentinel': the smoothness route (owner addendum 2026-12-20). The view
renderer runs at 28 MHz (a view appears sooner, drawn the same way) and the time it saves is waited out before the main
loop takes the player's next command, so the enemies get their original share; each pan step's body runs at 28 MHz, started
below the beam's view and held to its original time (the pan loop ticks the game clock once a step); the interrupt routine
runs at the game's own speed. NXC options: "Quick turning" (no wait) and "Fast slide" (steps not held).
Nothing is drawn by the hooks; no figure is converted. Facts and decisions: games/the_sentinel.md; hooks:
asm/the_sentinel_hooks.asm; sites: docs/sites/the_sentinel.json.

The verify replays the recording on the original and, at every hook site (a view, the main loop's start, a pan step, an
interrupt), runs the original and the build from the same state to the same resume point, interrupts left out (the frames
they would count are counted), and compares every register (R included), the memory, the ports, the CPU speed and the
build's own page; it times both (the build on the Next model: 28 MHz = 8 x, the video line from the time) and checks that
a view with the wait it owes and a pan step last their original time, that no step is drawn under the beam, that the
interrupt routine and every OUT (254) run at the game's own speed. looks(): how many more goes the player gets for each
enemy turn than in the original (1.00 = the same). auto may get many windows of one recording: what a short window cannot
answer (a hook or a planted fault its play never reaches) is judged over all of them.
"""
import collections
import os

from . import hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck

GAME = 'the_sentinel'
T = sitetable.load(GAME)
S = T.site
VIEW, STEPC, STEP = S('local.view.entry'), S('local.pan.step.call'), S('local.pan.step')
MAIN, FILL, TITLE_VIEW = S('local.main.entry'), S('local.colour.fill'), S('local.title.view')
MAINC, MAINJ = S('local.main.call'), S('local.main.jump')      # the only ways to MAIN: the wait lies on them
INSTALL, ISR, CLICK = S('local.irq.install'), S('irq.handler'), S('local.click')
MODE, STEPS = S('local.pan.mode'), S('local.pan.steps')
ROM_ORG = 0x386E                # not-address: the hook page's code starts in the 48K ROM's 0xFF span
PAGE = 24                       # not-address: the Next page at slot 1 (0x2000-0x3FFF): ROM copy + hooks + state
SLOT1 = 0x2000                  # not-address: slot 1's first address
STATE = (0x3CC0, 0x3D00)        # not-address: the hooks' state at the end of the 0xFF span (pace, R, latches)
V_HS = 0x3CE1                   # not-address: the latched caller speed (0xFF none), the asm's
V_ACC, V_SEG, V_FR = 0x3CC0, 0x3CC2, 0x3CC4     # not-address: the asm's: the main-line clock, its base line, interrupts
V_R = 0x3CE0                    # not-address: the asm's: R as the main-line hooks will put it back
V_DEBT, V_CAL = 0x3CCB, 0x3CCE  # not-address: the asm's: lines owed (3 bytes), this machine's 28 MHz ratio
T_LINE, NLINES, INT_LINE = 224, 312, 248        # not-address: T a line, lines a frame, the interrupt's line (48K)
VIEW_TOP = 8                    # not-address: the view's first pixel row, the status row above it
VIEW_LINES = 192                # not-address: the beam is below the picture from this line on
LOOKS_TOL = 0.03                # the player's goes for each enemy turn: within 3 % of the original's in every window
LOOKS_ALL = 0.01                # and within 1 % over all windows together, once their goes last LOOKS_MIN
LOOKS_MIN = 1000 * 312 * 224    # not-address: T, 1,000 frames of goes (fewer: a few lines of each hook weigh too much)
JPV = S('local.irq.jump')
RSP, RR, RPC, RT = 12, 15, 24, 25       # not-address: simulator register indexes
CMP = hooklib.CMP_R             # every register, R included (patch.preserve-r)
ATTR, ATTR_SIZE = hwaddr.ATTR, hwaddr.ATTR_SIZE     # the ULA colour cells
NO_SPRITES = True               # the smoothness route converts no figure: only the scenery map is asked (ENGINE_CONTRACT)
scenery_map = scenerypaint.ula_map      # the view is polygon fills, no tile map: the 768 colour cells
DEAD = 64                       # not-address: stack bytes below SP the hooks may use
TARGET_T = {(0, 0): 125800, (1, 0): 126300, (2, 0): 107550, (3, 0): 107550, (2, 1): 199000, (3, 1): 236500}
#          (mode, new rows): a step body's T on a 48K, the ULA's share of its memory accesses in it (SkoolKit's contended
#          simulator over the recording's steps at four places of the frame each; the plain simulator the verify runs the
#          original on leaves it out: 106,821 to 224,177). es_t x 224
VIEW_ULA = 1.023                # the same share for a view (1.020 to 1.027 by caller)
NEW_ROWS = 7                    # not-address: steps left after the DEC when an up / down step composes new rows
HK = {VIEW: ('e_view', 3, 'view'), STEPC: ('e_step', 3, 'step'), MAINC: ('e_main', 3, 'main'), MAINJ: ('e_main', 3, 'main'), FILL: ('e_fill', 3, 'fill')}
OPS = {VIEW: b'\xc3', STEPC: b'\xcd', MAINC: b'\xcd', MAINJ: b'\xc3', FILL: b'\xc3'}
INTER = {a + k: a for a, h in HK.items() for k in range(1, h[1])}
MENU_QUICK, MENU_FAST = 'Quick turning', 'Fast slide'
WHAT_QUICK = ('no wait after a turn, a look up or down or a new view: the next one can start as soon as the picture is '
              'there, so you get about 1.6 times as many looks for each enemy turn (easier than the original: off by default)')
WHAT_FAST = ('the view slides faster in every turn and look up or down, and the enemies\' clock, which counts the slide\'s '
             'steps, runs faster with it (changes the game: off by default)')
#          suffix            quick  fast   report label
BUILDS = (('_sprites', False, False, 'Speed     '), ('_quickturning', True, False, MENU_QUICK), ('_fastslide', False, True, MENU_FAST),
          ('_quick_and_slide', True, True, 'both options'))
QUICKS = tuple(label for _s, q_, _f, label in BUILDS if q_)      # the options without the wait: more looks


def load_profile():
    from . import enginekit
    return enginekit.load_profile(GAME)


def is_the_sentinel(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5]) + bytes(snap.banks[2])
                               + bytes(snap.banks[0]))
    return T.accepts(snap)


class Patch:
    name = 'The Sentinel: renderer at 28 MHz with its time given back, pan steps held, interrupt routine at the game\'s speed (hook page at slot 1)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # NEXLOAD's printer buffer: the stub puts 0x5B00-0x5BFF back (the tail is there)
    hook_page_data = b''
    stub_extra = b''
    setup_call = None
    ram_slot1_after_alt = True          # slot 1 = page PAGE (RAM): the hooks' state is written there
    altrom = (SLOT1, SLOT1)             # alt ROM image 1 = Sinclair's ROM whole (slot 0 reads it)

    def __init__(self, prof=None, code=None, fast=False, quick=False):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        code = bytearray(code or bytes.fromhex(h['rom']))
        for on, k in ((fast, 'v_fast'), (quick, 'v_quick')):
            if on:
                code[self.syms[k] - ROM_ORG] = 1
        self.code = bytes(code)
        self.fast, self.quick = fast, quick
        self.regblock = ROM_ORG + len(self.code)
        if self.regblock + 20 > STATE[0]:
            raise ValueError('hook code too long: it reaches the state')
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:STATE[1]]):
            raise ValueError('the hook span is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[SLOT1:hwaddr.BANK_SIZE])
        page[ROM_ORG - SLOT1:ROM_ORG - SLOT1 + len(self.code)] = self.code
        page[STATE[0] - SLOT1:STATE[1] - SLOT1] = bytes(STATE[1] - STATE[0])
        page[V_HS - SLOT1] = 0xFF
        self.page = bytes(page)
        self.slot1 = (PAGE, self.regblock)
        self.tail_addr = hwaddr.PRINTER_BUFFER
        isr = self.syms['isr_w'].to_bytes(2, 'little')
        self.sites = [(a, T.expected(n)[:k], OPS[a] + self.syms[s].to_bytes(2, 'little'))
                      for a, (s, k, _w), n in ((a, HK[a], nm) for a, nm in ((VIEW, 'local.view.entry'),
                                                                            (STEPC, 'local.pan.step.call'),
                                                                            (MAINC, 'local.main.call'),
                                                                            (MAINJ, 'local.main.jump'), (FILL, 'local.colour.fill')))]
        self.sites.append((INSTALL + 1, T.expected('local.irq.install')[1:3], isr))
        self.isr = isr
        self.extra_banks = {PAGE // 2: self.page + bytes(8192)}

    def apply(self, snap):
        if not is_the_sentinel(snap):
            raise ValueError('Not the supported The Sentinel snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        n = hwaddr.BANK_SIZE
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])


def as_z80(path, out):
    """A .szx start state written as a .z80 (SkoolKit: RAM and registers compared equal) for the converter; a .z80 as it is."""
    if not path.lower().endswith('.szx'):
        return path
    from skoolkit.snapshot import Snapshot, write_snapshot
    from skoolkit.simutils import from_snapshot, get_state
    from skoolkit.simulator import Simulator
    s = Snapshot.get(path)
    sim = from_snapshot(Simulator, s)

    class Tr:
        border = outfe = s.border
    sim.set_tracer(Tr())
    dst = os.path.join(out, os.path.splitext(os.path.basename(path))[0] + '.z80')
    ram, regs, state, machine = get_state(sim)
    write_snapshot(dst, ram, regs, state, machine)
    b = Snapshot.get(dst)
    bad = [k for k in ('pc', 'sp', 'i', 'im', 'iff1', 'a', 'f', 'bc', 'de', 'hl', 'ix', 'iy', 'border', 'r')
           if getattr(s, k, None) != getattr(b, k, None)]
    if list(s.ram(-1)) != list(b.ram(-1)) or bad:
        raise ValueError('the .z80 of %s differs from it (%s)' % (path, bad or 'RAM'))
    return dst


def build(z80, out, name, say=print):
    import hashlib
    import json
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok = True
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, hwaddr.PRINTER_BUFFER, True, quiet=True, keep_printer_buffer=True)
    bad = [x for n in (False, True) for x in check(plain, z80, None, (conv[1], conv[1] + len(conv[2])), nexload=n)]
    ok &= not bad
    say('Plain     : %s  %s  boot %s (with and without NEXLOAD; tail 0x%04X, written first by the game)' % (
        os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200], conv[1]))
    outs = {}
    for suffix, quick, fast, label in BUILDS:
        patch = Patch(fast=fast, quick=quick)
        f = os.path.join(out, name + suffix + '.nex')
        conv = zt.convert(z80, f, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        tail = (conv[1], conv[1] + len(conv[2]))
        b = [x for n in (False, True) for x in check(f, z80, patch, tail, nexload=n)]
        other = bytes(x ^ 0xFF for x in zt.rom48())
        b += [('over a system ROM that differs in every byte',) + tuple(x)
              for x in check(f, z80, patch, tail, nexload=True, sysrom=other)]
        ok &= not b
        outs[suffix] = (f, patch)
        say('%s: %s  %s  boot %s (hooks %d bytes at 0x%04X in page %d at slot 1, state 0x%04X-0x%04X, tail 0x%04X; '
            'alt ROM image 1 = Sinclair\'s ROM whole, also over a system ROM that differs in every byte)' % (
                label, os.path.basename(f), md5(f), 'OK' if not b else 'MISMATCH %s'
                % str(b[:3])[:200], len(patch.code), ROM_ORG, PAGE, STATE[0], STATE[1] - 1, conv[1]))
    data = {k: open(f, 'rb').read() for k, (f, _p) in outs.items()}
    base = data['_sprites']
    diff = lambda b: {i: y for i, (x, y) in enumerate(zip(base, b)) if x != y} if len(b) == len(base) else {}
    dq, df, dd = diff(data['_quickturning']), diff(data['_fastslide']), diff(data['_quick_and_slide'])
    pair = len(dq) == len(df) == 1 and {**dq, **df} == dd and len(dd) == 2
    say('Toggle    : "%s", "%s": the base with 1 byte changed each, both together with both bytes: %s' % (
        MENU_QUICK, MENU_FAST, 'OK' if pair else 'FAILED %s %s %s' % (dq, df, dd)))
    ok &= pair
    b = lambda k: os.path.basename(outs[k][0])
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=b('_sprites'), plain=os.path.basename(plain), colours={},
                       toggles={m: {'logic': True, 'what': w, 'default': b(k), 'loading': None, 'colours': {}}
                                for m, w, k in ((MENU_QUICK, WHAT_QUICK, '_quickturning'), (MENU_FAST, WHAT_FAST, '_fastslide'))},
                       other=[b('_quick_and_slide')]), f, indent=1)
    return ok, outs['_sprites'][1]


# ---------------------------------------------------------------------------------------------
# The build's Next side, as the verify models it
# ---------------------------------------------------------------------------------------------
class NextSide(hooklib.NextModel):
    """hooklib's Next model (NR 7 time, the video line) with the other port writes kept and every OUT (254) at another CPU
    speed than the game's (the one the original would make it at) counted."""

    def __init__(self, sim, speed=0, line=0, fast=8.0, game=0):
        hooklib.NextModel.__init__(self, sim, speed=speed, line=line, fast=fast)
        self.ports = []
        self.game, self.out_off = game, 0
        self.start = self.now()

    def write_port(self, regs, port, value, *x):
        if port & 0xFF == hwaddr.PORT_ULA:
            self.ports.append((hwaddr.PORT_ULA, value))
            if self.nr[7] & 3 != self.game:
                self.out_off += 1
            return
        if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
            return hooklib.NextModel.write_port(self, regs, port, value, *x)
        self.ports.append((port & 0xFF, value))


class _Ov:
    """64K view of the live memory for the original; writes stay in ov (a write below 0x4000 is counted: the build
    keeps 0x2000-0x3FFF as RAM)."""

    def __init__(self, get):
        self.get, self.ov, self.romw = get, {}, 0

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.BANK_SIZE:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The build: Sinclair's ROM at 0x0000-0x1FFF, the hook page (RAM, kept across events) at 0x2000-0x3FFF, the sites
    patched, the IM 2 jump's operand the wrapper's."""

    def __init__(self, get, rom, page, psite):
        _Ov.__init__(self, get)
        self.rom, self.page, self.psite = rom, page, psite
        self.pagew = 0
        self.seen = None                        # a call for each byte written to the picture (a pan step's rows)

    def __getitem__(self, a):
        if a < SLOT1:
            return self.rom[a]
        if a < hwaddr.BANK_SIZE:
            return self.page[a - SLOT1]
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        if v is not None:
            return v
        return self.get(a)

    def __setitem__(self, a, v):
        if a < SLOT1:
            self.romw += 1
        elif a < hwaddr.BANK_SIZE:
            if not STATE[0] <= a < STATE[1]:
                self.pagew += 1
            self.page[a - SLOT1] = v
        else:
            self.ov[a] = v
            if self.seen and a < ATTR:
                self.seen(a)


class _Ports:
    def __init__(self):
        self.ports = []

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        self.ports.append((port & 0xFF, value))


def _psite(patch):
    """The build's bytes over the original's: the patched sites and the IM 2 jump's operand (the build's
    local.irq.install stores the wrapper's address there)."""
    ps = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    ps[JPV + 1], ps[JPV + 2] = patch.isr[0], patch.isr[1]
    return ps


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _run(sim, stop, limit=40000000, watch=None):
    """Run to stop = (pc, sp); watch(pc) before each instruction when given. -> instructions run, or None at the limit."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    pc, sp = stop
    n = 0
    while R[RPC] != pc or R[RSP] != sp:
        if watch is not None:
            watch(R[RPC])
        ops[mem[R[RPC]]]()
        n += 1
        if n > limit:
            return None
    return n


def word(page, a):
    return page[a - SLOT1] | page[a + 1 - SLOT1] << 8


def put(page, a, v):
    page[a - SLOT1:a + 2 - SLOT1] = (v & 0xFFFF).to_bytes(2, 'little')


def _run_next(sim, stop, ns, page, watch=None, isr=False, limit=60000000):
    """_run for the build: the interrupts are left out, but each moves the hooks' clock as isr_w does (in no time)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    pc, sp = stop
    frame = NLINES * T_LINE
    due = INT_LINE * T_LINE
    while due <= ns.now() + (frame / 2 if isr else 0):      # the interrupt routine itself: the next one is a frame away
        due += frame
    n, last, at = 0, None, 0
    while R[RPC] != pc or R[RSP] != sp:
        if ns.t_last != last:                   # the speed changed: the T count of the next interrupt
            last = ns.t_last
            at = last + (due - ns.real) * ns._mult()
        if R[RT] >= at:
            page[V_FR - SLOT1] = page[V_FR - SLOT1] + 1 & 255
            line = ns.line()
            put(page, V_ACC, word(page, V_ACC) + (line - word(page, V_SEG) - 1) % NLINES + 1)
            put(page, V_SEG, line)
            due += frame
            last = None
        if watch is not None:
            watch(R[RPC])
        ops[mem[R[RPC]]]()
        n += 1
        if n > limit:
            return None
    return n


def owed(page):
    """The lines the build's hook page still owes the game (negative: it is that far behind)."""
    return int.from_bytes(page[V_DEBT - SLOT1:V_DEBT + 3 - SLOT1], 'little', signed=True)


def event(patch, kind, get, R, page, speed, rom, psite, fast=8.0):
    """Both machines from the same state to the same resume point. page: the build's hook page (kept); speed: the
    build's NR 7 at the site. -> (failures, info dict)."""
    from .simpool import machine
    Sim = _rw()
    sp0 = R[RSP]
    ret = get(sp0) | get((sp0 + 1) & 0xFFFF) << 8
    stop = {'step': (STEPC + 3, sp0), 'main': (MAIN, sp0 - 2 * (R[RPC] == MAINC) & 0xFFFF), 'fill': (FILL + 3, sp0)}.get(kind, (ret, (sp0 + 2) & 0xFFFF))
    fl, info = [], {}
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    tr = _Ports()
    so.set_tracer(tr)
    marks = {}
    if kind == 'step':
        def ow(pc):
            if pc == STEP + 3 and 'click' not in marks:
                marks['click'] = so.registers[RT] - R[RT]
        no = _run(so, stop, watch=ow)
    else:
        no = _run(so, stop)
    if no is None:
        return ['original did not reach the resume point'], info
    p = _OvP(get, rom, page, psite)
    sp = machine(Sim, p, list(R), 'p')
    hs = page[V_HS - SLOT1]
    game = hs if kind == 'isr' and hs < 4 else speed        # the game's own speed: the latched one inside a 28 MHz hook
    ns = NextSide(sp, speed, (INT_LINE + int(R[RT]) % (NLINES * T_LINE) // T_LINE) % NLINES, fast, game)
    debt0, cal0, fr0, acc0, seg0 = owed(page), word(page, V_CAL), page[V_FR - SLOT1], word(page, V_ACC), word(page, V_SEG)
    if kind != 'isr':                           # the clock's base: the interrupt this frame started with
        put(page, V_SEG, INT_LINE)
    line0, r0 = ns.line(), page[V_R - SLOT1]
    rows = []
    if kind == 'step':
        def seen(a):
            y = (a >> 8 & 7) | (a >> 2 & 0x38) | (a >> 5 & 0xC0)
            if y >= VIEW_TOP:                   # not the status row (the scanner's static)
                rows.append((y, ns.now()))
        p.seen = seen
    isr_speed = []

    def pw(pc):
        if pc == ISR and not isr_speed:
            isr_speed.append(ns.nr[7] & 3)
    try:
        npat = _run_next(sp, stop, ns, page, watch=pw if kind == 'isr' else None, isr=kind == 'isr')
    except Exception as x:                     # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]], info
    if npat is None:
        return ['hook did not reach the resume point'], info
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if o.romw:
        fl.append('the original wrote 0x0000-0x3FFF (the build keeps 0x2000-0x3FFF as RAM)')
    if p.romw or p.pagew:
        fl.append('the build wrote its ROM or hook page outside the state (%d, %d)' % (p.romw, p.pagew))
    if ns.nr[7] & 3 != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr[7] & 3))
    if page[V_HS - SLOT1] != hs:
        fl.append('the speed latch left at %02X (entered %02X)' % (page[V_HS - SLOT1], hs))
    if tr.ports != ns.ports:
        fl.append('port writes differ %s %s' % (tr.ports[:3], ns.ports[:3]))
    if ns.out_off:
        fl.append('%d OUT (254) not at the game\'s speed' % ns.out_off)
    if kind == 'isr':
        inside = ROM_ORG <= ret < STATE[0]          # a hook was interrupted (a wait): its copy of R gets the interrupt's fetches
        add = so.registers[RR] - R[RR] + 2 if inside else 0     # + 2: accepting it and the vector's JR, before this state
        if (page[V_R - SLOT1] - r0 - add) & 0x7F or (page[V_R - SLOT1] ^ r0) & 0x80:
            fl.append('the hook\'s R after an interrupt: %02X, was %02X, the original adds %d' % (page[V_R - SLOT1], r0, add & 0x7F))
        if isr_speed != [game]:
            fl.append('interrupt routine at speed %s, the game\'s is %d' % (isr_speed, game))
    top = sp.registers[RSP]
    for a in set(o.ov) | set(p.ov):
        if top - 128 <= a < top:
            if a not in o.ov and top - a > DEAD:
                fl.append('stack used %d bytes below SP' % (top - a))
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X: original %02X, patched %02X (SP %04X)' % (a, o.ov.get(a, get(a)), p.ov.get(a, get(a)), top))
            break
    t_o = so.registers[RT] - R[RT]
    t_p = ns.now() - ns.start
    info = dict(t_o=t_o, t_p=t_p, n_o=no)
    k = (1.0, 2.0, 4.0, fast)[speed]             # the original at the caller's speed: real time = T / k
    if kind == 'isr':
        ran = ((word(page, V_ACC) - acc0 & 0xFFFF) - (line0 - seg0)) % NLINES
        if page[V_FR - SLOT1] != fr0 + 1 & 255 or ran > 3 or (ns.line() - word(page, V_SEG)) % NLINES > 3:
            fl.append('the clock is wrong after an interrupt: %d lines off, base %d at line %d' % (ran, word(page, V_SEG), ns.line()))
    if kind == 'view':
        new, play = owed(page) - debt0, ret != TITLE_VIEW
        info.update(play=play, owed=new * T_LINE, calibrated=not cal0, t_48=VIEW_ULA * t_o)
        if not play or patch.quick:
            if owed(page):
                fl.append('%d lines owed after %s' % (owed(page), 'a title view' if not play else 'a view (Quick turning)'))
        elif cal0 and abs(t_p + new * T_LINE - VIEW_ULA * t_o / k) > 0.01 * t_o / k + 12 * T_LINE:
            fl.append('view time not kept: %d T + %d owed against the original %d (speed %d)' % (t_p, new * T_LINE, VIEW_ULA * t_o / k, speed))
    if kind == 'main':
        info['waited'] = max(debt0, 0)
        if owed(page):
            fl.append('%d lines still owed after the main loop\'s start' % owed(page))
        if not -T_LINE <= t_p - max(debt0, 0) * T_LINE <= 12 * T_LINE:
            fl.append('owed time not waited: %d T for %d lines' % (t_p, debt0))
    if not fl and kind == 'view':   # every colour cell equal after the view: the compare above covers each byte either
        info['cells'] = ATTR_SIZE    # side wrote, the rest keep the state both started from
        info['cells written'] = sum(1 for a in set(o.ov) | set(p.ov) if ATTR <= a < ATTR + ATTR_SIZE)
    if kind == 'fill':
        if speed < 2 and not VIEW_LINES <= ns.line() < NLINES - 85:     # not-address: the fill's own lines
            fl.append('colours filled under the beam (line %d)' % ns.line())
        if abs((debt0 - owed(page)) * T_LINE - t_p) > 12 * T_LINE:
            fl.append('the fill\'s wait is not taken off: %d T, %d lines off' % (t_p, debt0 - owed(page)))
    if kind == 'step':
        mode = get(MODE)
        last = o[STEPS] >= 0x80
        info.update(mode=mode, last=last, click=marks.get('click', 0))
        tgt = TARGET_T.get((mode, int(mode in (2, 3) and o[STEPS] == NEW_ROWS)))
        held = tgt is not None and not last and not patch.fast
        info['held'] = held
        if held:
            click, tgt = info['click'] / k, tgt / k
            info['t_48'] = info['click'] + TARGET_T[(mode, int(mode in (2, 3) and o[STEPS] == NEW_ROWS))]
            lo, hi = tgt * 0.98 + click, tgt * 1.02 + click + 9 * T_LINE    # a few lines of hook time and polls
            if not lo <= t_p <= hi:
                fl.append('pan step not held: %d T against the original %d (mode %d, target %d, speed %d)' % (
                    t_p, info['t_48'] / k, mode, tgt, speed))
        if rows and tgt is not None and not last and speed < 2:
            t0 = rows[0][1] // T_LINE           # the first row's line; the beam comes back to row y at NLINES + y
            base = t0 - t0 % NLINES
            bad = [y for y, t in rows if not VIEW_LINES <= t / T_LINE - base < NLINES + y]
            info['rows'] = len(set(y for y, _t in rows))
            if bad:
                fl.append('pan step drawn under the beam (%d of %d bytes, row %d first)' % (len(bad), len(rows), bad[0]))
    return fl, info


def verify(patch, rzx_path, stop=None, progress=None, collect=0):
    """Replay the RZX on the original; at every view, pan step and interrupt run the original and the build to the
    same point and compare (event). -> (Counter, examples, states, pace)."""
    from .build import rom48
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    rom = rom48()[:SLOT1]
    psite = _psite(patch)
    page = bytearray(patch.page)
    pace = collections.defaultdict(lambda: [0, 0.0, 0.0, 0])     # kind: calls, original T, build T, worst build T
    go = [0.0, 0.0]                     # the time of the player's goes (views, steps, waits) the enemies' clock runs in: both sides

    class H:
        def __init__(h):
            h.sim = None
            h.frame = 0
            h.prev = None
            h.ctx = []                          # [kind, return pc, return sp, click sp] of the hooks the build is inside

        def get(h, a):
            m = h.sim.memory
            a &= 0xFFFF
            return m.m[a] if hasattr(m, 'm') else m[a]

        def on_sim(h, sim):
            h.sim = sim
            c['segments'] += 1
            h.ctx = []

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def on_frame(h, n):
            h.frame = n
            c['frames'] += 1
            if progress and n % 1000 == 0:
                progress(n, c)

        def context(h, sp):
            """The build's NR 7 and speed latch where the original is now: inside a view or a step body 28 MHz with the
            game's speed latched (0: the recording's), in a click the game's."""
            if not h.ctx:
                return 0, 0xFF
            k, _p, _s, csp = h.ctx[-1]
            if k == 'step' and csp is not None and sp <= csp:
                return 0, 0xFF
            return 3, 0

        def before(h, pc):
            prev, h.prev = h.prev, pc
            R = h.sim.registers
            if pc in INTER and prev not in (pc - 1, pc - 2):
                h.fail('jump into a patched instruction', (pc,))
            if pc == MAIN and prev not in (MAINC, MAINJ):
                h.fail('the main loop entered from elsewhere, past the wait', (prev,))
            if pc == INSTALL:
                c['interrupt installs'] += 1
            if h.ctx:
                top = h.ctx[-1]
                if pc == top[1] and R[RSP] == top[2]:
                    h.ctx.pop()
                elif top[0] == 'step' and pc == CLICK and top[3] is None:
                    top[3] = R[RSP]
            if pc in HK:
                kind = HK[pc][2]
            elif pc == JPV and h.get(JPV) == 0xC3 and h.get(JPV + 1) | h.get(JPV + 2) << 8 == ISR:
                kind = 'isr'
            else:
                return
            speed, hs = h.context(R[RSP])
            if kind != 'isr' and h.ctx:
                h.fail('%s inside another hook' % kind, (h.ctx[-1][0],))
            page[V_HS - SLOT1] = hs
            c[kind] += 1
            title = kind == 'view' and h.get(R[RSP]) | h.get(R[RSP] + 1) << 8 == TITLE_VIEW     # long, and nothing owed
            want = collect and not title and sum(1 for s in states if s[0] == kind) < collect
            snap = (list(R), bytearray(h.get(a) for a in range(65536))) if want else None
            fl, info = event(patch, kind, h.get, R, page, speed, rom, psite)
            if snap:
                states.append((kind, speed, hs) + snap)
            for k in fl:
                h.fail('%s: %s' % (kind, k))
            if info:
                pk = pace[kind]
                pk[0] += 1
                pk[1] += info['t_o']
                pk[2] += info['t_p']
                pk[3] = max(pk[3], info['t_p'])
                if kind != 'isr' and info.get('play', True):    # the view that measures the machine too: its wait counts
                    go[0] += info.get('t_48', info['t_o'])
                    go[1] += info['t_p']
                    c['machine measured in play'] += bool(info.get('calibrated'))
                if info.get('waited'):
                    c['waits'] += 1
                c['visible: cells checked'] += info.get('cells', 0)
                c['visible: cells written'] += info.get('cells written', 0)
                if kind == 'step':
                    c['steps held' if info['held'] else 'steps not held'] += 1
            sp0 = R[RSP]
            if kind == 'view':
                h.ctx.append(['view', h.get(sp0) | h.get(sp0 + 1) << 8, sp0 + 2, None])
            elif kind == 'step':
                h.ctx.append(['step', STEPC + 3, sp0, None])

    hk = H()
    play_rzx(rzx_path, hk, stop=stop)
    go[1] += max(owed(page), 0) * T_LINE                # a view whose wait lies past the end of the run
    patch.pace = dict(frames=c['frames'], per={k: list(v) for k, v in pace.items()}, go=list(go))
    patch.cal = bytes(page[V_CAL - SLOT1:V_CAL + 2 - SLOT1])
    once = c['machine measured in play'] * NLINES * T_LINE      # a window from the middle of play: under a frame, once a game
    if not patch.quick and not patch.fast and abs(go[1] - go[0]) > LOOKS_TOL * go[1] + once:
        hk.fail('the player gets %.2f x the original\'s looks for each enemy turn' % looks(patch))
    return c, ex, states


def isr_at_r(patch, mem, R, rom, psite):
    """The interrupt taken while a hook holds R in A: between LD A,R and its store (the count goes into A), and just before
    LD R,A (setr starts again with the count in V_R). -> failures."""
    from .simpool import machine
    fl, sp0, Sim = [], R[RSP], _rw()
    for at, back, name in ((patch.syms['gr_s'], patch.syms['gr_s'], 'getr'), (patch.syms['sr_l'], patch.syms['setr'], 'setr')):
        put_ret = {sp0: at & 0xFF, sp0 + 1: at >> 8}
        get = lambda a: put_ret.get(a, mem[a])
        so = machine(Sim, _Ov(get), list(R), 'o')
        so.set_tracer(_Ports())
        _run(so, (at, sp0 + 2 & 0xFFFF))
        add = so.registers[RR] - R[RR] + 2          # + 2: accepting it and the vector's JR, before this state
        page = bytearray(patch.page)
        r0 = page[V_R - SLOT1] = 0x35
        sp = machine(Sim, _OvP(get, rom, page, psite), list(R), 'p')
        ns = NextSide(sp)
        if _run_next(sp, (back, sp0 + 2 & 0xFFFF), ns, page, isr=True, limit=2000000) is None:
            fl.append('%s: not resumed at %04X' % (name, back))
            continue
        a, v = sp.registers[0], page[V_R - SLOT1]
        got, was, other = (a, R[0], v == r0) if name == 'getr' else (v, r0, a == R[0])
        if (got - was - add) & 0x7F or (got ^ was) & 0x80 or not other:
            fl.append('%s: %02X, was %02X, the original adds %d' % (name, got, was, add & 0x7F))
    return fl


def looks(patch):
    """The player's goes (turns, looks up and down, new views) for each enemy turn, against the original (1.0 = the same):
    the enemies' clock runs with the time a go takes, so it is the original's time over the build's. Over the last verify."""
    o, b = patch.pace['go']
    return o / b if b else 0.0


def unit_tests(patch, states):
    """Every captured state again at all four CPU speeds (an interrupt also with and without a latched speed), from the
    build's page as the replay left it. -> Counter, failures end in FAIL!"""
    from .build import rom48
    c = collections.Counter()
    rom = rom48()[:SLOT1]
    psite = _psite(patch)
    for kind, speed0, hs0, R, mem in states:
        for speed in hooklib.CLOCKS:
            for hs in ((0xFF, speed) if kind == 'isr' else (0xFF,)):
                page = bytearray(patch.page)
                page[V_HS - SLOT1] = hs
                page[V_CAL - SLOT1:V_CAL + 2 - SLOT1] = getattr(patch, 'cal', b'\0\0')
                if kind == 'main':
                    page[V_DEBT - SLOT1:V_DEBT + 3 - SLOT1] = UNIT_DEBT
                sp_in = 3 if kind == 'isr' and hs != 0xFF else speed
                fl, _i = event(patch, kind, mem.__getitem__, R, page, sp_in, rom, psite)
                c['%s cases' % kind] += 1
                if fl:
                    c['%s: %s FAIL!' % (kind, fl[0])] += 1
        if kind == 'isr':
            fl = isr_at_r(patch, mem, R, rom, psite)
            c['isr cases while a hook holds R'] += 2
            for k in fl:
                c['isr while a hook holds R: %s FAIL!' % k] += 1
        if kind == 'isr':                       # the same interrupt, taken inside a hook's wait
            sp0 = R[RSP]
            back = {sp0: HOOK_PC & 0xFF, sp0 + 1: HOOK_PC >> 8}
            for r_ in (0x00, 0x7E, 0xFF):
                back.update({sp0: HOOK_PC & 0xFF, sp0 + 1: HOOK_PC >> 8})
                page = bytearray(patch.page)
                page[V_HS - SLOT1], page[V_R - SLOT1] = 0xFF, r_
                fl, _i = event(patch, kind, lambda a: back.get(a, mem[a]), R, page, 0, rom, psite)
                c['isr cases inside a wait'] += 1
                if fl:
                    c['isr inside a wait: %s FAIL!' % fl[0]] += 1
        if kind in ('view', 'step'):            # a machine whose 28 MHz is slower (memory wait states): measured at the first view
            page = bytearray(patch.page)
            for again in range(2):
                fl, _i = event(patch, kind, mem.__getitem__, R, page, 0, rom, psite, fast=SLOW_FAST)
            c['%s cases at a slower 28 MHz' % kind] += 1
            if fl:
                c['%s at %.1f x: %s FAIL!' % (kind, SLOW_FAST, fl[0])] += 1
    return c


SLOW_FAST = 6.5                 # 28 MHz with read wait states, against 3.5 MHz (hooklib.NextModel)
HOOK_PC = 0x3A00                # not-address: an address inside the hook code
UNIT_DEBT = (1000).to_bytes(3, 'little')        # not-address: lines owed at the main loop's start in a unit case

NEGATIVES = (   # (name, hook label, replacement bytes): each must be caught by the verify or the unit cases of a window
    ('R put back one M1 off (view hook)', 'neg_rv', b'\x06\x08'),
    ('the speed left at 28 MHz after a view', 'neg_vsp', b'\0\0\0'),
    ('the pan step not held (no wait)', 'neg_hold', b'\0\0\0'),
    ('the time a view saved not given back (the first beta\'s default: more looks for each enemy turn)', 'v_quick', b'\1'),
    ('the time a view saved never waited out', 'neg_main', b'\0\0\0'),
    ('pan steps started wherever the beam is', 'neg_beam', b'\0\0\0'),
    ('the colours of a new view filled wherever the beam is', 'neg_fill', b'\0\0\0'),
    ('the interrupt routine run at 28 MHz inside a view', 'neg_isp', b'\0\0\0'),
    ('R of an interrupt inside a wait lost', 'neg_ir', b'\0'),
)
REACHES = dict(neg_rv='view', neg_vsp='view', neg_hold='step', v_quick='view', neg_main='main',      # the hook that runs its bytes
               neg_beam='step', neg_fill='fill', neg_isp='isr', neg_ir='isr')


def negative_patches(patch):
    out = []
    for name, sym, new in NEGATIVES:
        off = patch.syms[sym] - ROM_ORG
        code = bytearray(patch.code)
        code[off:off + len(new)] = new
        out.append((name, Patch(patch.prof, bytes(code))))
    return out


def negative_window(patch, rzx, states, good, stop):
    """One window's outcome of every planted fault: 'caught' = the captured states (first: short) or the replay fail in a way
    the build itself does not (good: its failures here); None = the hook that holds the fault never ran in it."""
    out = {}
    for (name, q), (_n, sym, _b) in zip(negative_patches(patch), NEGATIVES):
        q.cal = patch.cal
        kind = REACHES[sym]
        bad = lambda c, end: any(k.endswith(end) and k not in good for k in c)
        got, ran = bad(unit_tests(q, states), 'FAIL!'), any(s[0] == kind for s in states)
        if not got:
            c = verify(q, rzx, stop=stop)[0]
            got, ran = bad(c, '!'), ran or c[kind]
        out[name] = 'caught' if got else 'missed' if ran else None
    return out


def judge_all(total, opts, goes, windows):
    """What no single window can answer, over all of them: every hook ran (default build: total, options: opts, Counters), the
    looks of all goes together (goes: {label: [original's time, build's]}), every planted fault caught. -> {failure: n}"""
    fails = {}
    for label, c, kinds in [('', total, ('view', 'step', 'isr', 'main', 'fill'))] + [(k + ': ', c, ('view', 'step', 'isr')) for k, c in opts.items()]:
        never = [k for k in kinds if not c[k]]
        if never:
            fails['%sa hook never ran in any window: %s' % (label, ', '.join(never))] = len(never)
    for label, (o, b) in goes.items():
        x = o / b if b else 0.0
        if label == '' and abs(x - 1) > (LOOKS_ALL if b >= LOOKS_MIN else LOOKS_TOL):
            fails['the player gets %.3f x the original\'s looks for each enemy turn over all windows' % x] = 1
        if label in QUICKS and x <= 1 + LOOKS_TOL:
            fails['%s: %.2f looks for each enemy turn over all windows' % (label, x)] = 1
    for name, v in windows.items():
        if v != 'caught':
            fails['negative control %s: %s' % ('not caught' if v == 'missed' else 'never reached', name)] = 1
    return fails


# What a key does when it is begun soon after a turn, a look or a new view: the build's file and the original, each from its own
# start, played by the frame with the same keys (the original with the ULA's share of its time). The wait before the main loop must
# take keys as the original's main loop does by then: a build that waits with the keys shut loses the press for as long as it is held.
KEY_EVENTS = {S('local.pan.step.call'): 'a turn', S('local.view.shown'): 'a new view', S('local.object.made'): 'made',
              S('local.command.refused'): 'refused', S('local.hyperspace'): 'hyperspace', S('local.pan.end'): 'end'}
KEY_CASES = (('look', 'U'), ('look', 'H'), ('turn', 'U'), ('view', 'U'), ('view', 'H'), ('sights', 'R'))
# The same begun while the picture still slides: the original's main loop starts at the stop and takes a key that is down then
KEY_EARLY = (('turn', 'H'), ('turn', 'U'), ('sights', 'B'), ('sights', 'R'), ('sights', 'H'))
EARLY_GAPS, EARLY_HOLDS = (-20, -10, -4, -1), (3, 21, 40)       # not-address: frames before the stop, frames held
HELD_TOL = 0.03                 # frames a turn with the key held on, against the original's
KEY_GAPS, KEY_HOLDS, KEY_LATE = (0, 3, 8, 14, 20, 28, 45), (3, 200), 8      # not-address: frames


class _Player:
    def __init__(self, snap, z80, nex=None):
        from skoolkit.cmiosimulator import CMIOSimulator
        from . import divergence, pacerun
        self.keys, start = {}, [(0, None, [])]
        if nex is None:
            o = pacerun.original_sim(z80)[0]
            sim = CMIOSimulator(divergence.tap_memory(o.memory), {})
            sim.registers[:] = list(o.registers)
            sim.registers[RT] = snap.tstates
            self.m = divergence.Machine(sim, None, snap.tstates, start)
        else:
            sim, st = pacerun.converted_sim(nex, snap.pc)
            self.m = divergence.Machine(sim, st, snap.tstates, start, pacerun.default_hook_code())
        self.m.held, self.mult = lambda f: self.keys.get(f, []), pacerun.MULT
        self.int_t, self.frame_c = pacerun.INT_T, divergence.FRAME_C

    def frame(self):
        """One frame -> the events in it"""
        m, got = self.m, []
        R, mem, ops, f = m.R, m.mem, m.ops, m.frame
        while m.frame == f:
            pc, t = R[RPC], R[RT]
            if pc in KEY_EVENTS:
                got.append(KEY_EVENTS[pc])
            ops[mem[pc]]()
            m.cyc += (R[RT] - t) * self.mult[m.nr.get(7, 0) & 3]
            if m.cyc >= m.next_int:
                m.frame, st = m.frame + 1, m.next_int
                m.next_int += self.frame_c
                m.ports.hold(m.held(m.frame))
                if R[26] and m.sim.accept_interrupt(R, mem, pc) and m.cyc < st + self.int_t * 8:
                    m.cyc += (13 if R[27] != 2 else 19) * 8
        return got

    def play(self, n, key=None, hold=0):
        for f in range(self.m.frame + 1, self.m.frame + hold + 1):
            self.keys[f] = [key]
        for _ in range(n):
            self.frame()

    def until(self, what, key=None):
        for _ in range(900):                         # not-address: frames
            if key:
                self.keys[self.m.frame + 1] = [key]
            if what in self.frame():
                return
        raise RuntimeError('%s never came' % what)

    def states(self):
        """The moments a turn, a look down, a U-turn's view and a look with the sights on are over"""
        for a, b, k in ((384, 391, '2'), (816, 822, 'ENTER'), (883, 889, 'ENTER'), (1493, 1499, '0')):      # not-address: the menus
            self.keys.update({f: [k] for f in range(a, b + 1)})
        self.play(1850)
        out, self.early = {}, {}
        for name, key in (('look', '8'), ('turn', '7')):
            out[name] = self.slide(name, key)
            self.play(80)
        self.play(46, '0', 6)
        self.play(266, 'B', 6)                       # the first command: the enemies' clock runs
        out['sights'] = self.slide('sights', '8')
        self.play(80)
        self.play(46, '0', 6)
        self.play(0, 'U', 6)
        self.until('a new view')
        while self.m.view()[S('local.colour.scheme') - 0x4000] != 0x83:     # not-address: until its colours are in
            self.frame()
        out['view'] = self.m.save()
        return out

    def slide(self, name, key):
        """A turn key held until its slide starts, to the slide's end -> the state there; .early: the way to it again"""
        before = self.m.save()
        self.until('a turn', key)
        starts = self.m.frame
        self.until('end')
        self.early[name] = before, key, starts, self.m.frame
        return self.m.save()

    def does_early(self, name, key, gap, hold):
        """As does(), the key begun -gap frames before the slide's end"""
        before, turn, starts, stop = self.early[name]
        self.m.restore(before)
        self.m.ports.hold([])
        self.keys = {f: [turn] for f in range(self.m.frame + 1, starts + 1)}
        for f in range(stop + gap, stop + gap + hold):
            self.keys[f] = self.keys.get(f, []) + [key]
        while self.m.frame < stop + max(0, gap + hold) + 150:       # not-address: frames
            for e in self.frame():
                if e not in ('end', 'a turn') and self.m.frame >= stop:
                    return e, self.m.frame - stop
        return 'nothing', 0

    def does(self, state, key, gap, hold):
        """(the first thing the game does, frames after the press)"""
        self.m.restore(state)
        self.m.ports.hold([])                        # the case before may have ended with its key down
        f = self.m.frame + 1 + gap
        self.keys = {k: [key] for k in range(f, f + hold)}
        for n in range(gap + 200):                   # not-address: frames
            for e in self.frame():
                if e != 'end' and n >= gap:
                    return e, n - gap
        return 'nothing', 0


    def turning(self, state, frames=900):
        """[the frame each turn of a held turn key starts to slide at]"""
        self.m.restore(state)
        self.m.ports.hold([])
        f, out, last = self.m.frame, [], -99
        self.keys = {k: ['7'] for k in range(f + 1, f + frames + 1)}
        for n in range(frames):
            if 'a turn' in self.frame():
                if n - last > 5:                     # not-address: a slide's steps come one or two frames apart
                    out.append(n)
                last = n
        return out


def key_cases(z80, nex, cases=KEY_CASES, gaps=KEY_GAPS):
    """-> Counter: the cases the same (within KEY_LATE frames), and 'FAIL!' for a press lost, late or doing something else"""
    from skoolkit.snapshot import Snapshot
    snap = Snapshot.get(z80)
    both = [_Player(snap, z80), _Player(snap, z80, nex)]
    st, c = [p.states() for p in both], collections.Counter()
    for early, sit, key in [(False,) + x for x in cases] + [(True,) + x for x in KEY_EARLY]:
        for gap in EARLY_GAPS if early else gaps:
            for hold in EARLY_HOLDS if early else KEY_HOLDS:
                o, b = (p.does_early(sit, key, gap, hold) if early else p.does(s[sit], key, gap, hold) for p, s in zip(both, st))
                same = o[0] == b[0] and abs(o[1] - b[1]) <= KEY_LATE
                c['keys after a turn' + ('' if same else ' FAIL!')] += 1
                c['keys that act'] += o[0] != 'nothing'
                if not same and c['  example'] < 4:
                    c['  example'] += 1
                    c['  %s after a %s, %d frames on, held %d: original %s, build %s' % (key, sit, gap, hold, o, b)] += 1
    for sit in ('sights', 'view'):                   # a turn key held on: with the sights on they go to the view's edge first
        o, b = (p.turning(s[sit]) for p, s in zip(both, st))
        n = min(len(o), len(b)) - 1
        x = (b[n] - b[0]) / (o[n] - o[0]) if n > 3 else 0
        c['held turns' + ('' if abs(x - 1) <= HELD_TOL else ' FAIL!')] += 1
        c['  a turn key held on after a %s: %d turns take %.3f of the original\'s time' % (sit, n, x)] += 1
    if not c['keys that act']:
        c['no key acted FAIL!'] = 1
    return c


def pace_lines(patch):
    """Per hook kind: calls a frame, the original's T and the build's real T (3.5 MHz T on the Next model) a call."""
    P = getattr(patch, 'pace', None)
    if not P:
        return []
    n = max(1, P['frames'])
    out = []
    for k, (calls, to, tp, worst) in sorted(P['per'].items()):
        out.append('%s: %d calls, %.3f a frame, original %.0f T a call, build %.0f T (x %.3f of the original), worst %.0f'
                   % (k, calls, calls / n, to / max(1, calls), tp / max(1, calls), tp / max(1.0, to), worst))
    return out


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (view renderer at 28 MHz, its time given back, pan steps held to their time, interrupt routine at the game\'s speed)'
        % GAME)
    z80 = as_z80(z80, out)
    from nexclash import buildcore
    buildcore._AUTO['z80'] = z80        # the ROM path check boots from the snapshot it reads as a .z80, not the .szx
    ok, patch = build(z80, out, name, say)
    say('Colours   : none changed: every pixel and attribute is the game\'s own (no figure converted)')
    total, ototal = collections.Counter(), collections.defaultdict(collections.Counter)
    goes, outcomes = collections.defaultdict(lambda: [0.0, 0.0]), []

    def add(label, p):
        for i in (0, 1):
            goes[label][i] += p.pace['go'][i]
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        total.update(c)
        add('', patch)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        if not u:
            fails['no unit case captured'] = 1
        good = set(fails)
        nq = min(quick or 3000, 3000)
        opts = {}
        for quick, fast, label in ((q_, f_, l_) for _s, q_, f_, l_ in BUILDS[1:]):
            op = Patch(fast=fast, quick=quick)
            cf = verify(op, r, stop=nq)[0]
            fails.update({'%s: %s' % (label, k): v for k, v in cf.items() if k.endswith('!')})
            opts[label] = looks(op)
            ototal[label].update(cf)
            add(label, op)
            if fast and (cf['steps held'] or not cf['steps not held'] and cf['step']) or not fast and cf['steps not held'] > cf['steps held']:
                fails['%s: steps held %d, not held %d' % (label, cf['steps held'], cf['steps not held'])] = 1
            if quick and (cf['waits'] or cf['view'] and looks(op) <= 1 + LOOKS_TOL):
                fails['%s: %d waits, %.2f looks for each enemy turn' % (label, cf['waits'], looks(op))] = 1
        kc = key_cases(z80, os.path.join(out, name + '_sprites.nex'))
        fails.update({k: v for k, v in kc.items() if k.endswith('FAIL!') or k.startswith('  ') and ': original' in k})
        for k in kc:
            if 'held on' in k:
                say('Keys      :' + k[1:])
        say('Keys      : %d presses begun %d frames before to %d after the end of a turn, a look or a new view, held %s frames: %d do what the original does '
            'then (within %d frames), %d of them an action' % (sum(v for k, v in kc.items() if k.startswith('keys after')), -min(EARLY_GAPS), max(KEY_GAPS),
                                                               ' or '.join(map(str, sorted({*KEY_HOLDS, *EARLY_HOLDS}))), kc['keys after a turn'], KEY_LATE, kc['keys that act']))
        w = negative_window(patch, r, states, good, nq)
        outcomes.append(w)
        say('Units     : %s; negative controls: %d of %d caught%s' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())), sum(v == 'caught' for v in w.values()), len(w),
            ''.join(', %s: %s' % (v or 'never reached', k) for k, v in w.items() if v != 'caught')))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d views, %d waits, %d pan steps (%d held), %d interrupts, %d installs; '
            'options and their pair %d frames each -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['view'], c['waits'], c['step'], c['steps held'], c['isr'],
                c['interrupt installs'], cf['frames'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('Visible   : %d colour cells checked after %d views (%d written by a view), 0 holding a figure colour '
            '(none in the original: no figure converted)' % (c['visible: cells checked'], c['view'],
                                                              c['visible: cells written']))
        say('Looks     : %.3f x the original\'s looks for each enemy turn, thinking time left out (1.00 +- %.2f asked); %s' % (
            looks(patch), LOOKS_TOL, ', '.join('%s %.2f' % x for x in opts.items())))
        for ln in pace_lines(patch):
            say('Pace      : ' + ln)
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    if total:
        allw = runchecks.over_windows(outcomes)
        runchecks.negatives(runchecks.RUN, allw)
        visiblecheck.report(runchecks.RUN, 'after every view the 768 screen colour cells of the build against the '
                            'original after the same view (the verify\'s memory compare of every byte either wrote)',
                            total['visible: cells checked'], 0, 0,
                            'the smoothness route converts no figure: the game draws in its own colours and the build '
                            'leaves every colour cell the original\'s, so no cell holds a figure colour in either')
        fails = judge_all(total, ototal, goes, allw)
        if not total['visible: cells checked']:
            fails['no colour cell checked'] = 1
        ok = ok and not fails
        say('All       : %d windows, %d frames together: %.3f x the original\'s looks for each enemy turn (1.00 +- %.2f asked over %.0f frames of goes); %s; '
            'planted faults caught in a window %d of %d -> %s' % (
                len(outcomes), total['frames'], goes[''][0] / max(1.0, goes[''][1]),
                LOOKS_ALL if goes[''][1] >= LOOKS_MIN else LOOKS_TOL, goes[''][1] / (NLINES * T_LINE),
                ', '.join('%s %d' % (k, total[k]) for k in ('view', 'main', 'fill', 'step', 'isr')),
                sum(v == 'caught' for v in allw.values()), len(allw), 'OK' if not fails else 'FAILED %s' % fails))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
