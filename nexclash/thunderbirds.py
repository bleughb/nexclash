"""Thunderbirds (Grandslam, 1989, 128K) - engine 'thunderbirds': the moving figures as hardware sprites over the game's own
screen. Mission 1 only (the recording's scope). Facts, design and results: games/thunderbirds.md and
docs/sites/thunderbirds.json.

The game plots each figure into a back buffer with one masked plotter (the figure's ink ANDed with the game's own depth
map), then copies the buffer to the screen. Hooks at the plotter's three store sites note each non-zero ink byte; the copier's
hook makes the noted pixels 4-bit sprites, one colour for each figure type, and changes the sprites and the screen together
while the beam is off the window. The original plot runs as the game wrote it, so every screen byte stays the original's. The
figure pass runs at 28 MHz inside a pace window whose length is counted from what the plot did.
The hook bytes come from the profile (asm/thunderbirds_hooks.asm, tools/asm2profile.py); no game data is stored here.
"""
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, sitetable, z80tonex as zt
from .detectors import is_thunderbirds      # noqa: F401  (the registry's detector)

ENGINE = 'thunderbirds'
T = sitetable.load(ENGINE)
S = T.site
BANK = hwaddr.BANK_SIZE
CODE_PAGE, ROM_PAGE = 24, 25                    # Next pages: the hooks' page, the ROM image the game sees (with the veneers)
TAIL_ADDR = S('start.tail')                     # 1605 bytes the whole recording never reads, writes or runs (measured)
CMP = tuple(hooklib.CMP)                        # all but R (the game never reads it: LD A,R is never run), T, MEMPTR

# site name: (veneer symbol, bytes the JP covers); the original bytes come from the sites table and the snapshot
SITES = {
    'local.pass.entry': ('v_pass', 3),
    'local.pass.exit': ('v_exit', 3),
    'plotter.write': ('v_s34', 3),
    'local.plot.store_right': ('v_s42', 3),
    'local.plot.store_noshift': ('v_s62', 3),
    'copier.entry': ('v_copy', 3),
    'local.isr.vector': ('v_int', 3),
}
ISR_VECTOR, ISR_HANDLER = S('local.isr.vector'), S('local.isr.handler')
PASS_ENTRY, PASS_EXIT = S('local.pass.entry'), S('local.pass.exit')
STORE_L, STORE_R, STORE_N = S('plotter.write'), S('local.plot.store_right'), S('local.plot.store_noshift')
COPIER = S('copier.entry')
BUFFER = S('buffer.base')
FIGURES = S('figure.table')
CALLER_MAIN = S('local.pass.caller_main')
# the bytes a JP leaves behind inside a patched site (nothing may jump to them)
INTERIORS = tuple(S(n) + k for n, (sym, c) in SITES.items() for k in range(1, c)) + (STORE_L + 3, STORE_N + 3, STORE_N + 4)


def load_profile():
    return enginekit.load_profile(ENGINE)


def _bank_of(snap, a):
    """(bank, offset) of a game address: banks 5 and 2 below 0xC000, the paged bank above."""
    if a < BANK:
        raise ValueError('site %04X is below RAM' % a)
    if a < 2 * BANK:
        return 5, a - BANK
    if a < 3 * BANK:
        return 2, a - 2 * BANK
    return snap.port7ffd & 7, a - 3 * BANK


KEYPAD_END = 0x3D00                             # the 128K ROM 1's keypad code runs from 0x386E to here (the charset follows)


class Patch:
    name = 'Thunderbirds: the figures as hardware sprites'
    uses_printer_buffer = False
    keep_printer_buffer = True              # 0x5B00 is read before it is written: NEXLOAD's leftovers there must stay
    hook_page_data = b''
    setup_call = 0xD000                     # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, hooks=True):
        self.hooks = hooks
        self.prof = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in self.prof['syms'].items()}
        self.sites = []
        self.extra_banks = {}
        if not hooks:
            self.stub_extra = b''
            self.setup_call = None
            return
        from .build import rom48
        rom = rom48()
        self.stub_extra = bytes.fromhex(self.prof['setup'])
        lo, hi = self.syms['ven'], self.syms['ven_end']
        if set(rom[lo:hi]) != {0xFF}:
            raise ValueError('the veneers would overwrite ROM code')
        self.slot1 = (ROM_PAGE, self.syms['regblock'])
        self.altrom = self.altrom0 = (lo, KEYPAD_END)
        self.ram = bytearray(8192)
        code = bytes.fromhex(self.prof['page'])
        self.ram[:len(code)] = code
        ven = bytes.fromhex(self.prof['ven'])
        self.ram[lo - 0x2000:hi - 0x2000] = ven
        self.page = bytearray(rom[0x2000:BANK])
        from skoolkit import ROM128, read_bin_file       # the recording's ROM 1: the game reads its keypad code as data
        self.page[lo - 0x2000:KEYPAD_END - 0x2000] = bytes(read_bin_file(ROM128[1], hwaddr.SCREEN))[lo:KEYPAD_END]
        self.page[lo - 0x2000:hi - 0x2000] = ven
        self.extra_banks = {CODE_PAGE // 2: bytes(self.ram) + bytes(self.page)}
        for name, (sym, n) in SITES.items():
            old = bytes.fromhex(T.sites[name]['bytes'])[:n]
            self.sites.append((S(name), old, bytes((0xC3,)) + zt.w16(self.syms[sym])))

    def apply(self, snap):
        bad = [c for c in T.check(snap) if c[0] != 'machine']       # (the converter's snapshot has no machine name)
        if bad or not snap.is128:
            raise ValueError('Not the supported Thunderbirds snapshot: %s' % (bad[:3],))
        banks = {i: bytearray(snap.banks[i]) for i in snap.banks}
        for a, old, new in self.sites:
            b, at = _bank_of(snap, a)
            if bytes(banks[b][at:at + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
            banks[b][at:at + len(new)] = new
        snap.banks = type(snap.banks)((i, bytes(banks[i])) for i in banks)


class PlainPatch(Patch):
    name = 'Thunderbirds plain conversion'

    def __init__(self):
        Patch.__init__(self, hooks=False)


def build(source, destination):
    p = Patch()
    zt.convert(str(source), str(destination), TAIL_ADDR, True, quiet=True, patch=p)
    return p



# ----------------------------------------------------------------------------------------------------------- verify
# The replay runs the ORIGINAL recording. At each hooked site the original's own state goes to both the original's
# instructions and the patched code (hook page, veneers, MMU, ports modelled), and registers and all RAM are compared at
# the meeting point. Separately from the hook, the original's own stores say which pixels the figures drew; the sprite
# layer after each pass must be exactly those pixels, in the figure's colour, and nothing else may have been drawn.
import collections
from collections import Counter, defaultdict

from . import simpool

FRAME_T = 70908                                 # 128K frame, T
FAST = 6.5                                      # 28 MHz's real factor with the read wait states (hooklib.NextModel)
ISR_END = ISR_HANDLER + 0x24                     # the handler's RET
DEAD = 64                                       # stack bytes below SP a hook may leave different
LOG_N, PLANE_LEN, OBJ_ID = 320, 128, 43         # the asm's constants (a mismatch shows as a verify failure)
WIN_Y, WIN_ROWS = 88, 96                        # the play window: screen rows 88-183 = the buffer's 96 rows
FIRST_STORES, EVERY_STORES = 40, 23             # stores whose hook runs against the original: the first of a pass, then 1 in
MEET = {PASS_ENTRY: PASS_ENTRY + 3, PASS_EXIT: PASS_EXIT + 3, STORE_L: STORE_L + 4, STORE_R: STORE_R + 3,
        STORE_N: STORE_R + 3, COPIER: None}       # the copier: its whole run, to its caller (meet())
KIND = {PASS_ENTRY: 'open', PASS_EXIT: 'exit', STORE_L: 'store', STORE_R: 'store', STORE_N: 'store', COPIER: 'copy'}
SEQUELS = {STORE_L: (1, 2), STORE_R: (1, 2), STORE_N: (1, 2)}      # the original's own next instructions inside a site


def _sym(patch, name):
    return patch.syms[name] - 0x2000


def meet(pc, regs, mem):
    """Where the original and the patched code meet again: (address, SP or None for any)."""
    sp = regs[12]
    if pc == COPIER:
        return mem[sp] | mem[sp + 1] << 8, sp + 2
    return MEET[pc], (None if KIND[pc] == 'store' else sp)


class View:
    """64K as the patched game sees it: game RAM with the sites changed, the ROM with the veneers, the hook page."""
    def __init__(self, mem, patch, st):
        self.mem = bytearray(mem)
        self.patch, self.st = patch, st
        self.model = None
        self.romw = 0
        self.rows = {}                          # screen row of the window: the real time of its first write

    def __len__(self):
        return 65536

    def __getitem__(self, a):
        if isinstance(a, slice):
            return bytes(self[i] for i in range(*a.indices(65536)))
        if a >= BANK:
            return self.mem[a]
        if a >= 0x2000:
            return self.st.code[a - 0x2000] if self.model.nr.get(0x51, 255) == CODE_PAGE else self.patch.page[a - 0x2000]
        return 0xFF

    def __setitem__(self, a, v):
        if a >= BANK:
            self.mem[a] = v
            if a < hwaddr.ATTR:
                self.rows.setdefault((a >> 5 & 0xC0) | (a >> 2 & 0x38) | (a >> 8 & 7), self.model.now())
        elif a >= 0x2000 and self.model.nr.get(0x51, 255) == CODE_PAGE:
            self.st.code[a - 0x2000] = v
        else:
            self.romw += 1


class Model(hooklib.NextModel):
    """hooklib's Next with the sprite state kept between hooks; an upload is checked against the 4-bit patterns on show."""
    def __init__(self, sim, st, speed=0):
        super().__init__(sim, speed, t_line=228, lines=311, fast=FAST)
        self.real = st.real
        self.nr[0x50] = self.nr[0x51] = 255
        self.nr[0x15] = st.layer
        self.pattern, self.attrs = st.pattern, st.attrs
        self._shown = None
        self.io = []
        self.uploads = set()
        self.t_attr = []                        # the real times of the first and the last attribute write

    def _attr(self, n, k, v):
        super()._attr(n, k, v)
        self.t_attr[1:] = [self.now()]
        if len(self.t_attr) == 1:
            self.t_attr *= 2

    def shown4(self):
        if not self.nr.get(0x15, 0) & 1:
            return set()
        return {(a[3] & 63) << 1 | (a[4] >> 6 & 1) for a in self.attrs if a[3] & 0x80}

    def write_port(self, regs, port, v, *args):
        if port & 255 == 0x5B:
            p = self.pidx >> 7
            if p not in self.uploads:
                self.uploads.add(p)
                if p in self.shown4():
                    self.c['upload into a pattern on show!'] += 1
            if not self.events or self.events[-1] != ('p', p):
                self.events.append(('p', p))
            self.pattern[self.pidx] = v
            self.pidx = (self.pidx + 1) & 0x3FFF
            self.c['pattern bytes'] += 1
        elif port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA, hwaddr.PORT_SPRITE_SLOT) or port & 255 == 0x57:
            super().write_port(regs, port, v, *args)
        else:
            self.io.append((port, v))


class State:
    """What persists between hooks: the code page (the hooks' state), the sprite attributes and patterns, the clock."""
    def __init__(self, patch):
        self.code = bytearray(patch.ram)
        self.pattern = bytearray(BANK)
        self.attrs = [[0] * 5 for _ in range(128)]
        self.layer = 1                          # the setup turns the layer on
        self.real = 0.0                         # real time so far, 3.5 MHz T
        self.speed = 0                          # NR 7 as the game runs now: 3 inside a window
        self.t_last = None                      # the original's time at the last event

    def v(self, patch, name):
        return self.code[_sym(patch, name)]


def exposed(rows, t_attr):
    """The window's screen rows the beam reaches between the row's new pixels and the sprites' change (either first): new pixels under old sprites, or old
    ones under new. rows: {screen row: time of its first write}, t_attr: the first and last attribute write."""
    out = []
    for y in range(WIN_Y, WIN_Y + WIN_ROWS):
        if y in rows and t_attr:
            lo, hi = min(rows[y], t_attr[0]), max(rows[y], t_attr[1])
            if (hi - y * 228) // FRAME_T != (lo - (y + 1) * 228) // FRAME_T:       # a line lasts 228 T
                out.append(y)
    return out


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def flat(sim):
    """The 64K the original sees now, as bytes."""
    m = sim.memory
    banks = getattr(m, 'banks', None)
    if banks is not None:
        return bytes(BANK) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[m.o7ffd & 7])
    return bytes(m[a] for a in range(65536))


def _patched(mem, patch):
    p = bytearray(mem)
    for a, old, new in patch.sites:
        p[a:a + len(new)] = new
    return p


def run_hook(patch, st, mem, regs, stop_pc, stop_sp=None, limit=4000000):
    """The patched code from regs to stop_pc (and stop_sp). -> (registers, view, model, real T at 3.5 MHz)."""
    v = View(mem, patch, st)
    s = simpool.machine(_rw(), v, list(regs), 'tb-hook')
    m = Model(s, st, st.speed)
    v.model = m
    R = s.registers
    t0 = m.now()
    n = 0
    ops = s.opcodes
    while n == 0 or R[24] != stop_pc or (stop_sp is not None and R[12] != stop_sp):
        ops[v[R[24]]]()
        n += 1
        if n > limit:
            raise AssertionError('hook did not reach %04X (at %04X)' % (stop_pc, R[24]))
    st.real = m.now()
    st.layer = m.nr.get(0x15, 0)
    return list(R), v, m, m.now() - t0


def run_original(mem, regs, stop_pc, stop_sp=None, limit=4000000):
    """The original code from regs to stop_pc (and stop_sp) on a copy of mem. -> (registers, memory, T)."""
    from skoolkit.simulator import Simulator
    s = simpool.machine(Simulator, bytearray(mem), list(regs), 'tb-ref', copy=True)
    R = s.registers
    n = 0
    ops, m = s.opcodes, s.memory
    while n == 0 or R[24] != stop_pc or (stop_sp is not None and R[12] != stop_sp):
        ops[m[R[24]]]()
        n += 1
        if n > limit:
            raise AssertionError('the original did not reach %04X (at %04X)' % (stop_pc, R[24]))
    return list(R), bytes(m), R[25] - regs[25]


def sprite_layer(st, problems=None):
    """{(x, y): (colour index, sprite)} the sprites show: 4-bit patterns, colour 0 transparent, sprite 0 in front."""
    out = {}
    if not st.layer & 1:
        return out
    for n in range(127, -1, -1):
        a = st.attrs[n]
        if not a[3] & 0x80:
            continue
        if not (a[3] & 0x40 and a[4] & 0x80):
            if problems is not None:
                problems.append('sprite %d is not a 4-bit pattern' % n)
            continue
        x0, y0 = (a[0] | (a[2] & 1) << 8) - 32, (a[1] | (a[4] & 1) << 8) - 32
        at = (a[3] & 63) << 8 | (a[4] >> 6 & 1) << 7
        for py in range(16):
            for px in range(16):
                v = st.pattern[at + py * 8 + px // 2]
                v = v >> 4 if px % 2 == 0 else v & 15
                if v and 0 <= x0 + px < 256 and WIN_Y <= y0 + py < WIN_Y + WIN_ROWS:
                    out[(x0 + px, y0 + py)] = (v + (a[2] >> 4) * 16, n)
    return out


def ink_pixels(addr, ink):
    """The screen pixels (x, y) one noted ink byte lights: buffer address, bit 7 the left."""
    row, col = (addr - BUFFER) >> 5, addr & 31
    return [(col * 8 + k, WIN_Y + row) for k in range(8) if ink >> (7 - k) & 1]


def screen_row(y):
    """The screen address of the first byte of pixel row y (0-191)."""
    return hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2


def figure_colour(mem, rec):
    """Palette index of the pixels of the record at address rec: 1 for a character, 17 for an object (body type, id >= 43)."""
    ident, kind = mem[rec + 2] & 0x7F, mem[rec + 3]
    return 17 if kind == 0 and ident >= OBJ_ID and ident != 0x7F else 1


def _regs_differ(want, got, skip=()):
    return [i for i in CMP if i not in skip and (bool(want[i]) != bool(got[i]) if i == 26 else want[i] != got[i])]


def verify(patch, rzx_path, stop=None, collect=0, progress=None, start=0, every=1, rows=None):
    """Replay the recording (see the section's note). every: only each Nth pass is run whole (1 = all). -> (Counter,
    examples[, states]); failure keys end in '!'."""
    from .rzx import trace
    c = Counter()
    ex = defaultdict(list)
    states = []
    st = State(patch)
    frame = [0]
    seq = [None, 0]                             # the site whose own instructions are running, how many are left
    t_in = [0.0]
    tsum = defaultdict(float)
    pace = {'orig': 0.0, 'patched': 0.0, 'n': 0, 't0': None, 'r0': None}
    menu = dict(pace)                           # the same for the other callers' passes
    scost = {False: [0, 0.0], True: [0, 0.0]}            # store hook runs and their real T, by whether the store is noted
    isr = [None, 0, 0, 0.0]                     # the handler's start, its T since the last event, 'the next event ends a copy', T held but not yet counted
    p = {'on': False, 'stores': [], 'buf': None, 'attr': None, 'n': 0, 'main': False}   # the pass in hand
    sym = patch.syms
    A_OPEN, A_WIN, A_LOGP, A_OVF, A_NSH, A_NEV, A_SH, A_PACE = (_sym(patch, k) for k in (
        'v_open', 'v_win', 'v_logp', 'v_ovf', 'v_nsh', 'v_nev', 'v_sh', 'v_pace'))
    LOG_END = sym['LOG_END']
    interiors = {a + i: a for a, k in ((STORE_L, 3), (STORE_R, 3), (STORE_N, 3)) for i in range(1, k)}
    table = {a: KIND[a] for a in MEET}
    ATTR0, ATTR1 = hwaddr.ATTR, hwaddr.ATTR + hwaddr.ATTR_SIZE

    def on_frame_end(sim):
        frame[0] += 1

    def keep(pc, regs, mem, tag=None):
        """A machine state for the unit cases: (pc, regs, 64K, code page, patterns, attributes, real T, speed, tag)."""
        if collect and sum(1 for x in states if x[0] == pc and x[8] == tag) < collect:
            states.append((pc, regs, mem, bytes(st.code), bytes(st.pattern), [list(a) for a in st.attrs], st.real, st.speed, tag))

    def fail(key, detail):
        c[key + '!'] += 1
        if len(ex[key]) < 5:
            ex[key].append(detail)

    def clock(regs):
        now = frame[0] * FRAME_T + regs[25]     # (the frames counted: a copy with the handler in it can last longer than a frame)
        if st.t_last is not None and now >= st.t_last:         # the handler's time at the game's own clock, the rest at the clock now
            st.real += isr[1] + (0 if isr[2] else max(0, now - st.t_last - isr[1]) / (FAST if st.speed == 3 else 1.0))
        isr[1] = isr[2] = 0
        st.t_last = now
        return now

    def word(at, add=0):
        v = (st.code[at] | st.code[at + 1] << 8) + add & 0xFFFF
        st.code[at], st.code[at + 1] = v & 255, v >> 8
        return v

    def handler(pc, regs):
        """The interrupt: its time, left out of an open window as its veneer does (hold / resume, whole lines)."""
        t = frame[0] * FRAME_T + regs[25]
        if pc == ISR_HANDLER:
            isr[0] = t
        elif isr[0] is not None:
            d, isr[0] = t + 10 - isr[0], None
            isr[1] += d
            c['interrupts'] += 1
            if st.code[A_WIN]:
                isr[3] += d / 228
                word(A_PACE + 14, int(isr[3]))
                isr[3] -= int(isr[3])

    def regs_x(regs):
        return p['mem'][regs[8] << 8 | regs[9]]

    def note(regs):
        """What the hook notes for a store it is not run on: the python reading of the same rule."""
        if not st.code[A_OPEN]:
            return
        if regs[24] == STORE_L:
            word(A_NSH, 1)
            word(A_SH, regs_x(regs) & 7)
        elif regs[24] == STORE_N:
            word(A_NEV, 1)
        hl = regs[6] << 8 | regs[7]
        ink = regs[4] if regs[24] == STORE_L else regs[5]
        if not ink or st.code[A_OPEN] != 1:
            return
        at = st.code[A_LOGP] | st.code[A_LOGP + 1] << 8
        if at >> 8 >= LOG_END >> 8:
            st.code[A_OVF] = (st.code[A_OVF] + 1) & 255
            return
        for k, b in enumerate((hl & 255, hl >> 8, ink, regs[9])):
            st.code[at - 0x2000 + k] = b
        at += 4
        st.code[A_LOGP], st.code[A_LOGP + 1] = at & 255, at >> 8

    def compare(kind, pc, regs, mem):
        to, sp = meet(pc, regs, mem)
        t_in[0] = st.real
        want, omem, t_orig = run_original(mem, regs, to, sp)
        if st.t_last is not None:
            st.t_last += t_orig
        got, v, model, t = run_hook(patch, st, _patched(mem, patch), regs, to, sp)
        bad = _regs_differ(want, got)
        if bad:
            fail('registers differ', {'pc': hex(pc), 'reg': bad[:6], 'orig': [want[i] for i in bad[:6]],
                                      'got': [got[i] for i in bad[:6]]})
        expected = bytearray(omem[BANK:0x10000])
        for a, old, new in patch.sites:
            expected[a - BANK:a - BANK + len(new)] = new
        actual = v.mem[BANK:]
        sp = want[12]
        expected[sp - DEAD - BANK:sp - BANK] = actual[sp - DEAD - BANK:sp - BANK]
        if actual != expected:
            badr = [a + BANK for a, (x, y) in enumerate(zip(expected, actual)) if x != y]
            fail('RAM differs', {'pc': hex(pc), 'kind': kind, 'count': len(badr), 'addresses': [hex(x) for x in badr[:8]]})
        c['RAM bytes compared'] += len(expected)
        if model.nr.get(0x51) != 255 or model.nr.get(0x50) != 255:
            fail('MMU not restored', {'pc': hex(pc)})
        if model.io:
            fail('extra port writes', {'pc': hex(pc), 'io': model.io[:4]})
        if v.romw:
            fail('hook wrote the ROM', {'pc': hex(pc), 'writes': v.romw})
        for k, n in model.c.items():
            if k.endswith('!'):
                fail(k[:-1], {'pc': hex(pc), 'n': n})
        if not model.burst_ok():
            fail('attribute writes not in one run', {'pc': hex(pc)})
        dark = exposed(v.rows, model.t_attr)
        if dark:
            fail('the beam shows the new screen under the old sprites', {'pc': hex(pc), 'frame': start + frame[0], 'rows': len(dark), 'first': dark[0]})
        c['sprite changes held against the beam'] += bool(model.t_attr)
        c['hooks run'] += 1
        c['hooks run ' + kind] += 1
        tsum[kind] += model.now() - t_in[0]
        return want, got, v, model, t_orig, t

    def on_pc(pc, sim):
        owner = interiors.get(pc)
        if owner is not None:
            if seq[0] == owner and (pc - owner) in SEQUELS.get(owner, ()):
                seq[1] -= 1
                if not seq[1]:
                    seq[0] = None
            else:
                fail('jump into a changed instruction', {'pc': hex(pc)})
            return
        regs = list(sim.registers)
        if pc in (ISR_HANDLER, ISR_END):
            return handler(pc, regs)
        kind = table[pc]
        m = p['mem'] = sim.memory
        if kind == 'store':
            seq[0], seq[1] = pc, len(SEQUELS[pc])
            if not p['on']:
                return
            hl = regs[6] << 8 | regs[7]
            ink = regs[4] if pc == STORE_L else regs[5]
            if ink:
                if hl >= BUFFER + WIN_ROWS * 32:
                    c['ink below the window (a wrapped head, restored by the game)'] += 1
                    if hl >= BUFFER + WIN_ROWS * 32 + 0x400:
                        fail('ink far outside the buffer', {'pc': hex(pc), 'hl': hex(hl)})
                elif hl < BUFFER:
                    fail('ink above the buffer', {'pc': hex(pc), 'hl': hex(hl)})
                else:
                    ix = regs[8] << 8 | regs[9]
                    p['stores'].append((hl, ink, (m[ix] >> 3 & 31) if (ix - FIGURES) % 4 == 0 else 0,
                                        figure_colour(m, ix) if (ix - FIGURES) % 4 == 0 else 1))
            c['stores'] += 1
            c['stores of ' + hex(pc)] += 1
            n = c['stores in whole passes']
            c['stores in whole passes'] += 1
            if n < FIRST_STORES or n % EVERY_STORES == 0:
                clock(regs)
                mem = flat(sim)
                keep(pc, regs, mem, bool(ink))
                want, got, v, model, t_orig, t = compare('store', pc, regs, mem)
                if model.nr[7] != st.speed:
                    fail('clock differs', {'pc': hex(pc), 'value': model.nr[7], 'want': st.speed})
                if st.code[A_OPEN]:
                    ts = scost[bool(ink)]
                    ts[0] += 1
                    ts[1] += t
            else:
                clock(regs)
                note(regs)
                ts = scost[bool(ink)]
                if st.code[A_OPEN] and ts[0]:
                    st.real += ts[1] / ts[0]            # the hook's time, as the runs of its kind took
            return
        now = clock(regs)
        if kind == 'open':
            p['n'] += 1
            p['on'] = p['n'] % every == 0
            p['main'] = False
            if not p['on']:
                return
            mem = flat(sim)
            ret = mem[regs[12]] | mem[regs[12] + 1] << 8
            p['main'] = ret == CALLER_MAIN + 3
            p['stores'] = []
            p['buf'] = mem[BUFFER:BUFFER + WIN_ROWS * 32]
            p['attr'] = mem[ATTR0:ATTR1]
            c['passes'] += 1
            c['passes main' if p['main'] else 'passes other'] += 1
            keep(pc, regs, mem, p['main'])
            want, got, v, model, t_orig, t = compare('open', pc, regs, mem)
            if model.nr[7] != 3:
                fail('clock differs', {'pc': hex(pc), 'value': model.nr[7], 'want': 3})
            st.speed = 3
            if st.code[A_OPEN] != (1 if p['main'] else 2) or not st.code[A_WIN]:
                fail('window not open on a pass', {'main': p['main'], 'v_open': st.code[A_OPEN]})
            w = pace if p['main'] else menu
            w['t0'], w['r0'] = now, st.real - t
            return
        if kind == 'copy':
            mem = flat(sim)
            mode = st.code[A_OPEN]
            keep(pc, regs, mem, mode)
            want, got, v, model, t_orig, t = compare('copy', pc, regs, mem)
            if model.nr[7] != st.speed:
                fail('clock differs', {'pc': hex(pc), 'value': model.nr[7], 'want': st.speed})
            if mode != 1 and any(a[3] & 0x80 for a in st.attrs):
                fail('a sprite left on show after a copy outside the main loop\'s pass', {'pc': hex(pc)})
            if st.code[A_OPEN] != mode or bool(st.code[A_WIN]) != bool(mode):
                fail('the copy left another window state', {'pc': hex(pc), 'mode': mode})
            isr[2] = bool(mode)                             # inside a pass the exit is next: the copy's time is counted
            return
        # exit: the pass's copy is done, the restore is next
        if not p['on']:
            return
        mem = flat(sim)
        buf = mem[BUFFER:BUFFER + WIN_ROWS * 32]
        screen = b''.join(mem[screen_row(WIN_Y + r):screen_row(WIN_Y + r) + 32] for r in range(WIN_ROWS))
        if p['main']:
            if screen != buf:
                fail('the screen is not the buffer after the copy', {'frame': start + frame[0]})
            if mem[ATTR0:ATTR1] != p['attr']:
                fail('a colour cell was written during the pass', {'frame': start + frame[0]})
            exp, over, wrap = {}, 0, {}
            for hl, ink, col0, col in p['stores']:       # a figure drawn later is in front
                # a byte whose column is left of the figure's first column is the plot's own wrap past the right edge:
                # the game puts it at the left edge of the next row, outside the figure's 4-byte-wide box
                into = wrap if (hl & 31) < col0 else exp
                for xy in ink_pixels(hl, ink):
                    if xy in exp:
                        over += 1
                    exp.pop(xy, None)
                    wrap.pop(xy, None)
                    into[xy] = col
            hidden = [xy for d_ in (exp, wrap) for xy in d_ if not (buf[(xy[1] - WIN_Y) * 32 + xy[0] // 8] >> (7 - xy[0] % 8)) & 1]
            for xy in hidden:                            # cleared by a figure drawn after it
                exp.pop(xy, None)
                wrap.pop(xy, None)
            c['figure pixels cleared by a later figure'] += len(hidden)
            new = set()
            for r in range(WIN_ROWS):
                for cx in range(32):
                    d = buf[r * 32 + cx] & ~p['buf'][r * 32 + cx] & 255
                    for k in range(8):
                        if d >> (7 - k) & 1:
                            new.add((cx * 8 + k, WIN_Y + r))
            if new - set(exp) - set(wrap):
                fail('figure pixel not drawn by a noted store', {'frame': start + frame[0], 'n': len(new - set(exp) - set(wrap)),
                                                                    'sample': sorted(new - set(exp) - set(wrap))[:4]})
            c['figure pixels wrapped past the right edge (the screen only: left at the cell colour)'] += len(wrap)
            c['figure pixels'] += len(exp)
            c['pixels overlapped by two figures'] += over
        keep(pc, regs, mem, p['main'])
        want, got, v, model, t_orig, t = compare('exit', pc, regs, mem)
        st.speed = 0
        if model.nr[7] != st.speed:
            fail('clock differs', {'pc': hex(pc), 'value': model.nr[7], 'want': st.speed})
        if st.code[A_OPEN] or st.code[A_WIN]:
            fail('window left open', {})
        w = pace if p['main'] else menu
        if w['t0'] is not None:
            w['orig'] += now + t_orig - w['t0']
            w['patched'] += st.real - w['r0']
            w['n'] += 1
            if rows is not None:
                rows.append((p['main'], now + t_orig - w['t0'], st.real - w['r0']))
        if p['main']:
            if st.code[A_OVF]:
                fail('log overflow', {'n': st.code[A_OVF]})
            problems = []
            layer = sprite_layer(st, problems)
            want_layer = {xy: (col, 0) for xy, col in exp.items()}
            got_c = {xy: v_[0] for xy, v_ in layer.items()}
            want_c = {xy: col for xy, col in exp.items()}
            if got_c != want_c or problems:
                d = set(got_c.items()) ^ set(want_c.items())
                fail('sprite layer differs', {'frame': start + frame[0], 'pixels': len(d), 'sample': sorted(d)[:4],
                                              'only in the sprites': sorted(set(got_c) - set(want_c))[:6],
                                              'only in the log': sorted(set(want_c) - set(got_c))[:6],
                                              'colour differs': sorted(xy for xy in got_c if xy in want_c and got_c[xy] != want_c[xy])[:6],
                                              'problems': problems[:3]})
            c['sprite pixels compared'] += len(want_c)
            c['most sprites on show'] = max(c['most sprites on show'], sum(1 for a in st.attrs if a[3] & 0x80))
        p['on'] = False
        if progress and c['passes'] % 200 == 0:
            progress(start + frame[0], c['passes'])

    pcs = set(table) | set(interiors) | {ISR_HANDLER, ISR_END}
    frames, err = trace(str(rzx_path), pcs, on_pc, stop, on_frame_end=on_frame_end)
    c['frames'] = frames
    if err:
        fail('the recording lost sync', {'message': str(err)[:200]})
    ex['hook time, real T at 3.5 MHz, a run'].append({k: round(v / max(1, c['hooks run ' + k]), 1) for k, v in tsum.items()})
    for name, w in (('pace', pace), ('pace of the menu', menu)):
        if w['n']:
            ex[name].append({'passes timed': w['n'], 'original T / pass': round(w['orig'] / w['n']),
                             'patched real T / pass': round(w['patched'] / w['n']),
                             'penalty %': round(100.0 * (w['patched'] - w['orig']) / w['orig'], 3)})
    return (c, dict(ex), states) if collect else (c, dict(ex))


def boot_check(nex, source, patch):
    """Boot the .nex in the Next model (nextboot.boot), with and without NEXLOAD's leftovers in the printer buffer: every
    register and the 48K the game sees at its first instruction (the sites changed, the start-up tail's own bytes
    excepted), the paged bank, and both alt ROM images. patch None: the plain conversion. -> problems"""
    import copy
    from . import nextboot
    s = zt.Z80Snapshot(str(source))
    want_banks = {b: bytearray(s.banks[b]) for b in s.banks}
    if patch is not None:
        for a, old, new in patch.sites:
            b, at = _bank_of(s, a)
            want_banks[b][at:at + len(new)] = new
    want = bytes(want_banks[5]) + bytes(want_banks[2]) + bytes(want_banks[s.port7ffd & 7])
    conv = zt.convert(str(source), os.devnull, TAIL_ADDR, True, quiet=True, patch=copy.deepcopy(patch) if patch is not None
                      else PlainPatch())
    tail_lo, tail = conv[1], conv[2]
    if patch is not None:                       # the start-up tail writes its register block into the image (regblock)
        regs = zt.build_tail(zt.Z80Snapshot(str(source)), tail_lo, patch.slot1, True)[3]
        rom_patch = copy.copy(patch)
        page = bytearray(patch.page)
        at = patch.syms['regblock'] - 0x2000
        page[at:at + len(regs)] = regs
        rom_patch.page = page
    bad = []
    for nl in (False, True):
        try:
            st = nextboot.boot(str(nex), s.pc, nexload=nl, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError, AssertionError) as e:
            bad.append(('boot never reached the game start', nl, str(e)[:160]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda hi, lo: R[hi] * 256 + R[lo]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11),
               "BC'": w(18, 19), "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14],
               'R': R[15], 'IM': R[27], 'IFF': bool(R[26])}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy,
               "BC'": s.bc_, "DE'": s.de_, "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i,
               'R': s.r, 'IM': s.im, 'IFF': bool(s.iff1)}
        bad += [('register at the game start', nl, k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        diffs = [a for a in range(BANK, 0x10000) if mem[a] != want[a - BANK] and not tail_lo <= a < tail_lo + len(tail)]
        if diffs:
            bad.append(('RAM at the game start differs', nl, len(diffs), ['%04X' % a for a in diffs[:6]]))
        if st.get('p7ffd', s.port7ffd) & 0x1F != s.port7ffd & 0x1F:
            bad.append(('7FFD at the game start', nl, '%02X' % st.get('p7ffd'), '%02X' % s.port7ffd))
        if patch is not None:
            for n, img in ((0, nextboot.alt_image0(rom_patch)), (1, nextboot.alt_image(rom_patch))):
                if bytes(st['alt'][n]) != bytes(img):
                    bad.append(('alt ROM image differs', nl, n))
            bad += [('ROM access', nl, x) for x in st['bad']]
    return bad


# ----------------------------------------------------------------------------------------------------- unit cases
# States verify collected: (pc, registers, 64K, code page, patterns, attributes, real T, speed, tag). tag: for a store,
# whether it carried ink; for the open, exit and copy events, whether the pass is a main pass (a copy: a window open).
NEG_STOP = 1200
PACE_LIMIT = 2.0                # per cent: the pace meter's limit for a timed pass against the original's
CELLS = (hwaddr.ATTR, hwaddr.ATTR + hwaddr.ATTR_SIZE)


def _state(patch, x, speed=None):
    """A hook state from a captured one: only the run-time state (the code page from s_tab to the veneers) and the
    sprites' patterns and attributes are copied; the code is the patch's own, so a broken build's fault is never
    replaced by the good build's bytes."""
    st = State(patch)
    lo, hi = _sym(patch, 's_tab'), _sym(patch, 'v_pass')
    st.code[lo:hi] = x[3][lo:hi]
    st.pattern[:] = x[4]
    st.attrs = [list(a) for a in x[5]]
    st.speed = x[7] if speed is None else speed
    return st


def _case(patch, x, speed=None, tweak=None):
    """Original and patched code from the captured state x (tweak(st, mem) may change both first)."""
    pc, regs = x[0], x[1]
    mem = bytearray(x[2])
    st = _state(patch, x, speed)
    if tweak:
        tweak(st, mem)
    to, sp = meet(pc, regs, mem)
    want, omem, _t = run_original(mem, regs, to, sp)
    got, v, model, _t = run_hook(patch, st, _patched(mem, patch), regs, to, sp)
    return want, omem, got, v, model, st, mem


def _same(patch, name, c, want, omem, got, v, model, mem):
    """Registers, RAM, MMU, ports, ROM, burst rule and the colour cells, as the replay checks them."""
    if _regs_differ(want, got):
        c[name + ': registers differ!'] += 1
    expected = bytearray(omem[BANK:0x10000])
    for a, old, new in patch.sites:
        expected[a - BANK:a - BANK + len(new)] = new
    actual = v.mem[BANK:]
    sp = want[12]
    expected[sp - DEAD - BANK:sp - BANK] = actual[sp - DEAD - BANK:sp - BANK]
    if actual != expected:
        c[name + ': RAM differs!'] += 1
    if bytes(v.mem[CELLS[0]:CELLS[1]]) != bytes(mem[CELLS[0]:CELLS[1]]):
        c[name + ': a colour cell was written!'] += 1
    if model.nr.get(0x51) != 255 or model.nr.get(0x50) != 255:
        c[name + ': MMU not restored!'] += 1
    if model.io or v.romw:
        c[name + ': stray port or ROM write!'] += 1
    for k, n in model.c.items():
        if k.endswith('!'):
            c[name + ': ' + k] += n
    if not model.burst_ok():
        c[name + ': attribute writes not in one run!'] += 1
    if exposed(v.rows, model.t_attr):
        c[name + ': the beam shows the new screen under the old sprites!'] += 1


def _expect(recs, entries, buf):
    """The layer the original's own stores imply: {(x, y): colour}. A later figure wins; ink the final buffer no longer holds is gone."""
    out = {}
    for slot, row, col, ink in entries:
        if col < (recs[slot][0] >> 3 & 31):             # the plot's wrap past the right edge: not in the figure's box
            continue
        ident, kind = recs[slot][2] & 0x7F, recs[slot][3]
        colour = 17 if kind == 0 and ident >= OBJ_ID and ident != 0x7F else 1
        for xy in ink_pixels(BUFFER + row * 32 + col, ink & buf[(row, col)]):
            out[xy] = colour
    return out


def _synthetic(recs, entries, buf):
    """A tweak that gives the copier's hook inside a pass these records, this log and this buffer."""
    def tweak(st, mem):
        for k in range(6):
            rec = recs.get(k, (0, 0, 0x7F, 0))
            mem[FIGURES + 4 * k:FIGURES + 4 * k + 4] = bytes(rec)
        log = _sym(_PATCH[0], 'log')
        for n, (slot, row, col, ink) in enumerate(entries):
            addr = BUFFER + row * 32 + col
            st.code[log + 4 * n:log + 4 * n + 4] = bytes((addr & 255, addr >> 8, ink, (FIGURES + 4 * slot) & 255))
            mem[addr] = buf[(row, col)]
        base = _PATCH[0].syms
        at = base['log'] + 4 * len(entries)
        st.code[base['v_logp'] - 0x2000], st.code[base['v_logp'] - 0x2000 + 1] = at & 255, at >> 8
        st.code[base['v_ovf'] - 0x2000] = 0
        st.code[base['v_open'] - 0x2000] = 1
    return tweak


_PATCH = [None]


def _synthetic_cases():
    ch, ob = (64, 64, 5, 0), (64, 64, 50, 0)
    full = lambda *keys: {k: 0xFF for k in keys}
    cases = {}
    cases['a pass with no ink'] = ({}, [], {})
    cases['the right edge, the last row'] = ({0: (224, 114, 5, 0)}, [(0, 95, 31, 0xFF)], full((95, 31)))
    cases['an object is yellow, a character cyan'] = (
        {0: ch, 4: (128, 64, 50, 0)}, [(0, 40, 8, 0xF0), (4, 41, 16, 0x0F)], full((40, 8), (41, 16)))
    cases['ink a later figure cleared'] = ({0: ch}, [(0, 45, 9, 0xFF)], {(45, 9): 0x0F})
    cases['an object drawn over a character'] = ({0: ch, 4: ob}, [(0, 45, 9, 0xFF), (4, 45, 9, 0xFF)], full((45, 9)))
    cases['a character drawn over an object'] = ({0: ob, 1: ch}, [(0, 45, 9, 0xFF), (1, 45, 9, 0xFF)], full((45, 9)))
    cases['a figure wrapped past the right edge'] = ({0: (248, 64, 5, 0)}, [(0, 50, 31, 0xFF), (0, 51, 0, 0xF0)], full((50, 31), (51, 0)))
    recs, entries, buf = {}, [], {}
    for k in range(6):
        recs[k] = (32 * k, 64, 50 if k >= 4 else 5, 0)
        for row in (40, 63):
            for col in (4 * k, 4 * k + 3):
                entries.append((k, row, col, 0x81))
                buf[(row, col)] = 0xFF
    cases['all 24 sprites'] = (recs, entries, buf)
    return cases


def unit_tests(patch, states, neg=True):
    """Cases the recording does not reach, from the states verify collected:
    1. every store and copy hook entered at each of the four CPU speeds: the original's registers and RAM, the same state and the same
       sprite layer, and the incoming speed back at its exit (hooklib.every_site);
    2. the copier in a menu pass and outside a pass, with every sprite shown first: none left shown; the sprites and the copy at 12 places of the beam
       round the frame: never a line of the window shown between them;
    3. the figure window entered at each speed: back at that speed at its end;
    4. synthetic passes (no ink, the right edge, an object, a later figure clearing ink, two overlaps, all 24 sprites):
       the sprite layer is exactly the pixels the log implies, in the figure's colour, every figure pixel on the
       screen is under an opaque sprite pixel, no colour cell is written, and the old set is hidden;
    5. a full log: the store is dropped and counted, registers and RAM the original's;
    6. an interrupt inside a hook and in the game's code: the game's handler keeps what it uses, and after it (it leaves the ROM in slot 1,
       as the machine does at its writes to port 0x7FFD) the page and the selected register number are back;
       inside a pace window it runs at the game's own speed, is left out of the window, and the window's speed is back.
    -> Counter, failures end in '!'"""
    c = Counter()
    _PATCH[0] = patch
    by = defaultdict(list)
    for x in states:
        by[(x[0], x[8])].append(x)
    sites = [(pc, tag) for pc in (STORE_L, STORE_R, STORE_N) for tag in (False, True) if by.get((pc, tag))]
    sites += [(COPIER, mode) for mode in (0, 1, 2) if by.get((COPIER, mode))]
    timed = [i - _sym(patch, 's_tab') for n, k in (('v_pace', 26), ('v_speed', 1), ('v_ispd', 1)) for i in range(_sym(patch, n), _sym(patch, n) + k)]

    def every(i, k):
        want, omem, got, v, model, st, mem = _case(patch, by[sites[i]][0], k)
        _same(patch, 'site %04X' % sites[i][0], c, want, omem, got, v, model, mem)
        ram = bytearray(v.mem[BANK:])
        sp = got[12]
        ram[sp - DEAD - BANK:sp - BANK] = bytes(DEAD)
        code = bytearray(st.code[_sym(patch, 's_tab'):_sym(patch, 'v_pass')])
        for j in timed:                                     # the clock's own state follows the clock
            code[j] = 0
        return model.nr[7], (tuple(got[j] for j in CMP), bytes(ram), bytes(code),
                             tuple(sorted(sprite_layer(st).items())))
    ec, rows = hooklib.every_site(list(range(len(sites))), every)
    for k, v in ec.items():
        c['every site, every speed: ' + k] += v
    for r in rows:
        if not r['ok'] and c['  example'] < 3:
            c['  example'] += 1
            c['  every site: %04X tag %s at speed %d' % (sites[r['site']] + (r['clock'],))] += 1
    # 2. sprites hidden
    hides = {2: 'copier in a menu pass', 0: 'copier outside a pass'}

    def hide(pc, x, speed):
        def all_shown(st, mem):
            st.code[_sym(patch, 'v_n')] = 24
            st.code[_sym(patch, 'v_base')] = speed % 2 * 32
            for n in range(128):
                st.attrs[n] = [32, 32, 0, 0xC0 | (n >> 1), 0x80 | (n & 1) << 6]
        want, omem, got, v, model, st, mem = _case(patch, x, speed, all_shown)
        fl = []
        if _regs_differ(want, got):
            fl.append('registers differ')
        if model.nr[7] != speed:
            fl.append('exit speed')
        base = speed % 2 * 32
        return fl, {n for n in range(base, base + 24) if st.attrs[n][3] & 0x80}
    for mode, nm in hides.items():
        if by.get((COPIER, mode)):
            c.update(hooklib.hide_cases(by[(COPIER, mode)][:1], {COPIER: nm}, hide))
    for mode in (0, 1):
        for x in by.get((COPIER, mode), ())[:1]:
            for k in range(12):
                def at_line(st, mem, k=k):
                    st.code[_sym(patch, 'v_n')] = 24
                    st.real = FRAME_T * (7 + k / 12) + 900
                want, omem, got, v, model, st, mem = _case(patch, x, 3, at_line)
                _same(patch, 'the copy with the beam at a place of the frame', c, want, omem, got, v, model, mem)
                c['the copy with the beam at a place of the frame: cases'] += 1
    # 3. the window at each speed
    opens, exits = by.get((PASS_ENTRY, True)), by.get((PASS_EXIT, True))
    if opens and exits:
        for k in range(4):
            st = _state(patch, opens[0], k)
            regs, mem = opens[0][1], _patched(opens[0][2], patch)
            got, v, model, _t = run_hook(patch, st, mem, regs, MEET[PASS_ENTRY], regs[12])
            st.speed = 3
            regs2, mem2 = exits[0][1], _patched(exits[0][2], patch)
            got2, v2, model2, _t = run_hook(patch, st, mem2, regs2, MEET[PASS_EXIT], regs2[12])
            c['figure window at speed %d: cases' % k] += 1
            if model2.nr[7] != k:
                c['figure window: the incoming speed not back at its end!'] += 1
    # 4. synthetic passes
    base = by.get((COPIER, 1))
    if base:
        for name, (recs, entries, buf) in _synthetic_cases().items():
            want, omem, got, v, model, st, mem = _case(patch, base[0], 3, _synthetic(recs, entries, buf))
            _same(patch, name, c, want, omem, got, v, model, mem)
            problems = []
            layer = sprite_layer(st, problems)
            exp = _expect(recs, entries, buf)
            seen = {xy: p_[0] for xy, p_ in layer.items()}
            if seen != exp or problems:
                c[name + ': the sprite layer differs from the log!'] += 1
            lit = {xy for xy, p_ in layer.items()}
            screen_new = {xy for xy in exp}
            if screen_new - lit:
                c[name + ': a figure pixel is not under a sprite pixel!'] += 1
            shown = sum(1 for a in st.attrs if a[3] & 0x80)
            if shown != st.code[_sym(patch, 'v_n')]:
                c[name + ': sprites on show differ from the new set!'] += 1
            if name == 'all 24 sprites' and shown != 24:
                c[name + ': not 24 sprites on show!'] += 1
            c['synthetic: ' + name] += 1
            c['synthetic pixels compared'] += len(exp)
    # 5. a full log
    stores = by.get((STORE_L, True))
    if stores:
        def full_log(st, mem):
            at = patch.syms['LOG_END']
            st.code[_sym(patch, 'v_logp')], st.code[_sym(patch, 'v_logp') + 1] = at & 255, at >> 8
            st.code[_sym(patch, 'v_open')] = 1
        want, omem, got, v, model, st, mem = _case(patch, stores[0], 3, full_log)
        _same(patch, 'full log', c, want, omem, got, v, model, mem)
        if st.code[_sym(patch, 'v_ovf')] != 1 or st.code[_sym(patch, 'v_logp') + 1] != patch.syms['LOG_END'] >> 8:
            c['full log: the store was not dropped and counted!'] += 1
        c['full log: cases'] += 1
    # 6. the interrupt
    if opens:
        for page in (CODE_PAGE, 255):
            for chosen in (0x43, 7):
                for window in (False, True):
                    c['an interrupt: cases'] += 1
                    for w in _interrupt_case(patch, opens[0], page, chosen, window):
                        c['an interrupt with page %d in slot 1%s: %s!' % (page, ', a window open' if window else '', w)] += 1
    return c


def _interrupt_case(patch, x, page, chosen, window=False):
    """The vector's JP run from the captured state x with `page` in slot 1 and register `chosen` selected; the game's handler replaced by what it does
    to the paging. -> what is wrong."""
    st = _state(patch, x, 0)
    regs, mem = list(x[1]), _patched(x[2], patch)
    back = 0x2100 if page == CODE_PAGE else regs[24]            # not-address: a place in the hook page
    sp = regs[12] - 2
    mem[sp], mem[sp + 1] = back & 255, back >> 8
    regs[12], regs[24], regs[26] = sp, ISR_VECTOR, 0
    v = View(mem, patch, st)
    s = simpool.machine(_rw(), v, list(regs), 'tb-int')
    at = _sym(patch, 'v_pace') + 14
    st.code[_sym(patch, 'v_win')], st.code[_sym(patch, 'v_speed')] = int(window), 1        # the game at 7 MHz, the window at 28
    held = st.code[at] | st.code[at + 1] << 8
    m = v.model = Model(s, st, 3 if window else 0)
    m.nr[0x51], m.sel = page, chosen
    R, bad, met = s.registers, [], 0
    for _ in range(600):
        if R[24] == back and met:
            break
        if R[24] == ISR_HANDLER:
            met += 1
            if bytes(v[(ISR_HANDLER + i) & 65535] for i in range(4)) != b'\xE5\xC5\xF5\xD5':
                bad.append('the handler does not keep HL, BC, AF and DE')
            if [i for i in CMP if i not in (0, 1, 2, 3, 12, 24) and R[i] != regs[i]]:      # AF and BC: kept by it, never read
                bad.append('the handler gets other registers')
            m.nr[0x50] = m.nr[0x51] = 255
            if m.nr[7] != (1 if window else 0):
                bad.append('the handler runs at another speed')
            m.real += 20 * 228                                  # its 20 lines
            R[24], R[12], R[26] = v[R[12]] | v[R[12] + 1] << 8, R[12] + 2, 1
            continue
        s.opcodes[v[R[24]]]()
    if met != 1 or R[24] != back:
        return bad + ['the handler run %d times, not back' % met]
    if [i for i in CMP if i not in (12, 24, 26) and R[i] != regs[i]] or R[12] != sp + 2 or not R[26]:
        bad.append('registers differ after it')
    if m.nr[0x51] != page or m.nr[0x50] != 255:
        bad.append('the page is not back')
    if m.sel != chosen:
        bad.append('the selected register number is not back')
    if m.nr[7] != (3 if window else 0):
        bad.append('the speed is not back')
    held = (st.code[at] | st.code[at + 1] << 8) - held
    if held not in ((20, 21) if window else (0,)):
        bad.append('%d lines left out of the window, not 20' % held)
    if v.romw or m.io:
        bad.append('stray writes')
    return bad


# the broken builds: each a byte pattern in the code page (found, never guessed) and its replacement
def _bytes(*parts):
    return bytes(b for p in parts for b in (p if isinstance(p, (bytes, tuple)) else (p,)))


NEGATIVES = (
    # name: (pattern in the code page, offset of the byte(s) changed, new bytes)
    ('a later figure\'s clearing ignored', (b'\xFD\x6E\x00\xFD\x66\x01\xA6\xE1\xB6\x77', 6, b'\x00')),
    ('the fifth attribute byte never written', (b'\x01\x57\x05\xED\xB3', 2, b'\x04')),
    ('objects drawn as characters', (b'\x0E\x10\xFD\x71\x02', 1, b'\x00')),
    ('characters drawn yellow', (b'\x0E\x00\xDD\x7E\x03\xB7', 1, b'\x10')),
    ('the caller\'s speed not restored', (('v_speed', b'\xF5\x3A', b'\xED\x92\x07\xF1'), 4, b'\x00\x00\x00')),
    ('a colour cell written by a store hook', (('v_nsh', b'\x23\x22', b'\xDD\x7E\x00'), 0, b'\x32\x00\x58\x00')),   # INC HL / LD (v_nsh),HL
    ('the copy\'s own time left out of the window', (b'\xD1\x19\x11', 3, b'\xEE\x02')),       # the pass's fixed time without T_COPY and T_FIX
    ('the menu\'s pass without its window', (b'\x3E\x01\x28\x01\x3C\x32', 4, b'\xAF')),   # v_open 0 for the menu
)
SYMBOL_NEGATIVES = (               # (name, symbol, new first bytes): the library or a routine made inert
    ('the figure window never waits', 'hlib_pace_wait', b'\xC9'),
    ('the old sprites stay', 'hide_all', b'\xC9'),
    ('the sprites change with the beam on the window', 'beam', b'\xC9'),
    ('the interrupt counted in the window', 'int_in', b'\xC9'),
)
NO_PAGE_BACK = 'the interrupt leaves the ROM in slot 1'
NEGATIVE_NAMES = [n for n, _ in NEGATIVES] + [n for n, _, _ in SYMBOL_NEGATIVES] + ['a store site left unhooked', NO_PAGE_BACK]


def negative_patches(patch):
    """-> {name: a Patch with that one fault}. A colour cell written during a pass is the sixth pattern above."""
    import copy
    out = {}
    for name, (pat, off, new) in NEGATIVES:
        p = copy.deepcopy(patch)
        if isinstance(pat, tuple):                              # (symbol, the bytes before its address, the bytes after)
            pat = pat[1] + zt.w16(p.syms[pat[0]]) + pat[2]
        code = bytes(p.ram)
        at = code.find(pat)
        if at < 0 or code.find(pat, at + 1) >= 0:
            raise AssertionError('negative %r: the pattern is not unique in the code page' % name)
        p.ram[at + off:at + off + len(new)] = new
        out[name] = p
    for name, sym, new in SYMBOL_NEGATIVES:
        p = copy.deepcopy(patch)
        a = p.syms[sym] - 0x2000
        p.ram[a:a + len(new)] = new
        out[name] = p
    p = copy.deepcopy(patch)
    p.sites = [x for x in p.sites if x[0] != STORE_R]
    out['a store site left unhooked'] = p
    p = copy.deepcopy(patch)
    for image in (p.ram, p.page):                               # NEXTREG $51,A in the interrupt's veneer, in the code page and in the ROM
        at = bytes(image).index(b'\xED\x92\x51', p.syms['v_int'] - 0x2000)
        image[at:at + 3] = bytes(3)
    out[NO_PAGE_BACK] = p
    for p in out.values():
        p.extra_banks = dict(p.extra_banks)
        p.extra_banks[CODE_PAGE // 2] = bytes(p.ram) + bytes(p.page)
    return out


def run_negative(broken, rzx, stop, states):
    """A broken build through the replay and the unit cases: -> the failure keys that caught it."""
    c, ex = verify(broken, rzx, stop=stop)
    keys = [k for k, v in c.items() if k.endswith('!') and v]
    for k in ('pace', 'pace of the menu'):
        if k in ex and abs(ex[k][0]['penalty %']) > PACE_LIMIT:
            keys.append('%s %+.1f%%' % (k, ex[k][0]['penalty %']))
    keys += [k for k, v in unit_tests(broken, states, neg=False).items() if k.endswith('!') and v]
    return keys


def _negative(z80, name, rzx, stop, states):
    return name, run_negative(negative_patches(Patch())[name], rzx, stop, states)


def auto(a, z80, name, out, say):
    """nexclash.py auto: the plain conversion and the sprite build, each boot-checked; with --rzx the replay proof, the
    unit cases and the broken builds."""
    import concurrent.futures
    from pathlib import Path
    from . import runchecks
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    md5 = lambda f: hashlib.md5(Path(f).read_bytes()).hexdigest()
    say('Game      : Thunderbirds (Grandslam, 1989, 128K), Mission 1')
    say('Engine    : thunderbirds; the original plot runs unchanged, the figures\' ink noted at the plotter\'s three stores '
        'and shown as 4-bit hardware sprites (bright cyan characters, yellow objects) over the ULA screen; the figure pass in a '
        '28 MHz pace window')
    ok = True
    plain = out / (name + '.nex')
    zt.convert(str(z80), str(plain), TAIL_ADDR, True, quiet=True, patch=PlainPatch())
    bad = boot_check(plain, z80, None)
    ok = ok and not bad
    say('Plain     : %s  %s  boot %s' % (plain.name, md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    spr = out / (name + '_sprites.nex')
    patch = build(z80, spr)
    bad = boot_check(spr, z80, patch)
    ok = ok and not bad
    say('Sprites   : %s  %s  boot %s' % (spr.name, md5(spr), 'OK (registers, the 48K the game sees, 7FFD, both alt ROM images; '
                                                          'converter loader and NEXLOAD)' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    (out / (name + '_outputs.json')).write_text(json.dumps(dict(default=spr.name, plain=plain.name, colours={}), indent=1))
    rzxs = list(getattr(a, 'rzx', None) or [])
    if not rzxs:
        say('Verify    : not requested; boot evidence only')
        say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
        return bool(ok)
    quick = getattr(a, 'quick', None)
    states = []
    for path in rzxs:
        c, ex, got = verify(patch, path, stop=quick, collect=4)
        states += got
        fail = {k: v for k, v in c.items() if k.endswith('!')}
        pace = (ex.get('pace') or [{}])[0]
        menu = (ex.get('pace of the menu') or [{}])[0]
        pace_ok = all(abs(x.get('penalty %', 0.0)) <= PACE_LIMIT for x in (pace, menu))
        ok = ok and not fail and pace_ok and c['passes main'] > 0
        say('Verify    : %s %d frames%s: %d hooks run, %d passes (%d main), %d RAM bytes, %d figure pixels, %d sprite pixels compared: %s' % (
            Path(path).name, c['frames'], ' (stop %d)' % quick if quick else '', c['hooks run'], c['passes'], c['passes main'],
            c['RAM bytes compared'], c['figure pixels'], c['sprite pixels compared'],
            'IDENTICAL' if not fail else 'FAILED %s' % fail))
        say('            most sprites on show %d; pace over %d timed passes %+.3f%% (limit %.0f%%)%s; pixels cleared by a later figure %d, '
            'overlapped %d, ink below the window (a wrapped head, undone by the game) %d' % (
                c['most sprites on show'], pace.get('passes timed', 0), pace.get('penalty %', 0.0), PACE_LIMIT,
                '' if pace_ok else ' BEYOND THE LIMIT', c['figure pixels cleared by a later figure'],
                c['pixels overlapped by two figures'], c['ink below the window (a wrapped head, restored by the game)']))
        say('            pace of the equipment menu over %d passes %+.3f%%; %d sprite changes held against the beam' % (
            menu.get('passes timed', 0), menu.get('penalty %', 0.0), c['sprite changes held against the beam']))
        for k, v in ex.items():
            if not k.startswith('pace'):
                say('            %s: %s' % (k, str(v)[:300]))
    counts = unit_tests(patch, states)
    fail = {k: v for k, v in counts.items() if k.endswith('!')}
    need = counts.get('every site, every speed: cases') and counts.get('synthetic: all 24 sprites') and \
        counts.get('copier in a menu pass hook ok') and counts.get('figure window at speed 3: cases')
    ok = ok and not fail and bool(need)
    say('Unit      : %s: %s' % ('PASSED' if not fail and need else 'FAILED', dict(counts)))
    names = NEGATIVE_NAMES
    stop = min(x for x in (quick, NEG_STOP) if x)
    with concurrent.futures.ProcessPoolExecutor(min(len(names), os.cpu_count() or 1)) as pool:
        neg = list(pool.map(_negative, [z80] * len(names), names, [rzxs[0]] * len(names), [stop] * len(names), [states] * len(names)))
    missed = [n for n, keys in neg if not keys]
    ok = ok and not missed
    runchecks.negatives(runchecks.RUN, {n: bool(keys) for n, keys in neg})
    say('Negatives : %d of %d broken builds caught (%s, %d frames, then the unit cases)%s' % (
        len(neg) - len(missed), len(neg), Path(rzxs[0]).name, stop, '; MISSED %s' % missed if missed else ''))
    for n, keys in neg:
        say('            %s: %s' % (n, ', '.join(keys)[:150] or 'NOT CAUGHT'))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return bool(ok)
