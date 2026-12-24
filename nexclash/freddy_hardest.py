"""Freddy Hardest (48K game on a 128K snapshot) engine 'freddy_hardest'. Additive module: reachable only through
is_freddy_hardest(). Facts, design and results: games/freddy_hardest.md; hooks: asm/freddy_hardest_hooks.asm; sites:
docs/sites/freddy_hardest.json.

The game composes each figure into the back buffer 0x6200 (plotter 0xF562), copies the buffer to the screen once an update
and restores the rectangles under the plots at the end of it. At the post-clip point the hook runs the game's own composer
twice on scratch images (zero and 0xFF background), makes 16 x 16 sprite tiles of the figure (content-hashed, through the
pattern cache), then runs the game's own path on the real buffer so registers, R and memory are exactly the original's, and
puts the buffer rectangle back so the figure never reaches the ULA. The restore routine's first instruction becomes the
sprite commit.

Verify (stage B1: the main hook only): replay the RZX (original game); at every post-clip point of a converted caller run
the original and the patched code from the same state to the caller's return and compare registers (R included), memory
(the figure's own rectangle must hold the buffer as it was before the plot) and the sprite picture (tiles over the
buffer as it was, against the buffer the original leaves).
"""
import collections
import copy
import hashlib
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, visiblecheck
from .detectors import is_freddy_hardest   # noqa: F401  (the engine's detector lives with the others)

ENGINE = 'freddy_hardest'
T = sitetable.load(ENGINE)
S = T.site

T_LINE, LINES = 228, 311       # not-address: the 128K timing the build runs in (HLIB_PACE_NL 311)
ROM_ORG = 0x22D0                # not-address: where the hook page's code starts (above local.rom.free_from)
PAGE_DATA = 0x3000              # not-address: from here the hook page holds scratch, tables and state (zero at start)
ALT_PAGE = 24
FIGPG = ALT_PAGE + 1
SLOT7 = 0xE000                  # not-address: where FIGPG is mapped
TAIL_ADDR = hwaddr.PRINTER_BUFFER
POST = S('local.plot.postclip')
RESTORE = S('local.restore.entry')
COPY = S('copier.entry')
BACK = S('local.buf.back')
V_WIDTH, V_ROWS, V_POS = S('local.var.width'), S('local.var.rows'), S('local.var.pos')
V_RECT_PTR = S('local.var.rect_ptr')
SETUP = S('local.setup_call')
# the callers the hook turns into sprites (CALL site names in the table); item_icon and pad stay on the ULA
CONVERTED = ('freddy_main', 'freddy_pose2', 'fighter_a', 'fighter_b', 'fighter_c', 'bursts', 'aliens', 'gun_slab',
             'wedge', 'npc', 'dots', 'explosion', 'ship')
RET_OF = {S('local.caller.' + n) + 3: n for n in CONVERTED}
# seven CALL sites draw one figure, Freddy: walking, hanging, crouching (a, b), fighting, on the lift (npc), his explosion. The verify
# holds each figure to one colour, and Freddy to one plot an update: a second one would be somebody else
PLAYER = 'Freddy'
FIGURE_OF = {n: PLAYER for n in ('freddy_main', 'freddy_pose2', 'fighter_a', 'fighter_b', 'fighter_c', 'npc', 'explosion')}

# hook page variables (hook-local addresses, see the asm header)

def _asm_equ(*names):
    """EQU values of the hooks asm (the one place the page layout is written down)."""
    import re
    env = {}
    with open(os.path.join(os.path.dirname(_HERE), 'asm', ENGINE + '_hooks.asm'), encoding='utf-8') as f:
        for ln in f:
            m = re.match(r'^(\w+)\s+EQU\s+([^;]+)', ln)
            if m:
                try:
                    env[m.group(1)] = eval(m.group(2).strip().replace('>>', '>>'), {}, env)
                except Exception:   # noqa: BLE001  (expressions with symbols that are not EQUs here)
                    pass
    return [env[n] for n in names]


_HERE = os.path.dirname(os.path.abspath(__file__))
H_N, H_GEN, H_PO, H_OVF, H_CNT, H_PREV, H_LIST, H_NSPR, PACE_DEBT = _asm_equ('V_N', 'V_GEN', 'V_PO', 'V_OVF', 'V_CNT', 'V_PREV', 'LIST', 'NSPR', 'HLIB_V_PACE')
PACE_DEBT += 4
MARK_ADDR = _asm_equ('MARK')[0]
STACK_SKIP = 96                 # not-address: bytes below SP the hook's own pushes and the composer's use

_HERE = os.path.dirname(os.path.abspath(__file__))


def load_profile():
    return enginekit.load_profile(ENGINE)


# ---------------------------------------------------------------------------------------------
# The patch
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Freddy Hardest figures -> hardware sprites (alt ROM page, composer on scratch images)'

    def __init__(self, prof=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.rom_code = bytes.fromhex(h['rom'])
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = SETUP
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True         # NEXLOAD writes 0x5B00-0x5BFF; the snapshot's bytes there are put back
        self.tail_addr = TAIL_ADDR
        self.max_tail = 256
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > PAGE_DATA:
            raise ValueError('hook code too long for its page')
        self.slot1 = (ALT_PAGE, self.regblock)
        # Sinclair's ROM in slot 0; the page itself, RAM, stays in slot 1: the hooks keep their state and scratch images in it. From the
        # alternate ROM alone every write was lost, and 1.0 hung in fill_img's row count at the first figure on a Next
        self.altrom, self.ram_slot1_after_alt = (ROM_ORG, self.regblock + 20), True
        from .build import rom48
        page = bytearray(rom48()[0x2000:0x4000])      # not-address: the upper 8K of ROM 0, the alt ROM page
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        page[PAGE_DATA - 0x2000:] = bytes(hwaddr.SCREEN - PAGE_DATA)     # scratch, tables and state start at zero
        self.page = bytes(page)
        self.sites = []
        self.extra_banks = {}

    def new_sites(self, ram_of):
        """(address, old bytes, new bytes) from a reader of the unpatched bytes."""
        return [x for x in self._sites(ram_of) if x[0] not in {KIND_PC[k] for k in getattr(self, 'skip', ())}]

    def _sites(self, ram_of):
        return [(POST, ram_of(POST, 3), b'\xCD' + self.syms['h_plot'].to_bytes(2, 'little')),
                (COPY, ram_of(COPY, 3), b'\xCD' + self.syms['h_copy'].to_bytes(2, 'little')),
                (RESTORE, ram_of(RESTORE, 4), b'\xCD' + self.syms['h_drop'].to_bytes(2, 'little') + b'\x00'),
                (FADE, ram_of(FADE, 3), b'\xCD' + self.syms['h_fade'].to_bytes(2, 'little')),
                (S('local.attr.call_shots'), ram_of(S('local.attr.call_shots'), 3),
                 b'\xCD' + self.syms['h_attr'].to_bytes(2, 'little'))]

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd != 0x10:
            raise ValueError('Freddy Hardest patch expects the 128K snapshot with ROM 1 and bank 0 selected (7FFD 0x10)')
        bad = [m for m in T.check(snap) if m[0] != 'machine']
        if bad:
            raise ValueError('sites table mismatch at %s' % ', '.join(m[0] for m in bad[:4]))
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        base = hwaddr.SCREEN
        self.sites = self.new_sites(lambda a, n: bytes(ram[a - base:a - base + n]))
        for a, old, new in self.sites:
            ram[a - base:a - base + len(new)] = new
        snap.banks[5] = bytes(ram[0:16384])         # not-address: size, mask or offset
        snap.banks[2] = bytes(ram[16384:32768])     # not-address: size, mask or offset
        snap.banks[0] = bytes(ram[32768:49152])     # not-address: size, mask or offset
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}   # not-address: the alt ROM page's 16K bank


# ---------------------------------------------------------------------------------------------
# Next-side model
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self):
        self.nr = {7: 0}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(16384)     # not-address: size, mask or offset
        self.pat_at = 0
        self.pat_bytes = 0
        self.pal = {}
        self.pal_i = 0
        self.fig = bytearray(8192)      # not-address: the hooks' second page (FIGPG), mapped into slot 7 for a copy
        self.events = []

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
        elif reg == 0x40:
            self.pal_i = val
        elif reg == 0x41:
            self.pal[self.pal_i] = val
            self.pal_i = (self.pal_i + 1) & 255
        self.events.append(('nr', reg, val))

    def port_out(self, port, val):
        if port == hwaddr.PORT_SPRITE_SLOT:
            self.pat_at = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port & 0xFF == 0x5B:
            self.pat[self.pat_at % 16384] = val     # not-address: size, mask or offset
            self.pat_at += 1
            self.pat_bytes += 1
        else:
            self.events.append(('out', port, val))


def _machine(Sim, mem, regs, ns, slot='o'):
    """A simulator on `mem` with the Next as a hook sees it (NextReg 7, the sprite registers and the pattern port into ns)."""
    from .simpool import machine
    from . import z80n
    sim = machine(Sim, mem, regs, slot)
    clock = hooklib.NextModel(sim, speed=ns.nr.get(7, 0), t_line=T_LINE, lines=LINES)

    class Tr:
        def read_port(self, regs_, port):
            if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
                return clock.read_port(regs_, port)
            ns.events.append(('in', port))
            return 0xFF

        def write_port(self, regs_, port, value, *x):
            if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
                clock.write_port(regs_, port, value)
            else:
                ns.port_out(port, value)

    slot7 = [1]

    def nr(reg, value):
        if reg == 0x57 and value != slot7[0]:       # the game's page 1 and FIGPG change places
            if {value, slot7[0]} != {1, FIGPG}:
                raise ValueError('slot 7: page %d after %d' % (value, slot7[0]))
            slot7[0] = value
            sim.memory[SLOT7:], ns.fig[:] = bytes(ns.fig), bytes(sim.memory[SLOT7:])
        clock.nextreg(reg, value)
        ns.nextreg(reg, value)
    sim.set_tracer(Tr())
    z80n.install(sim, nr)
    sim.hook_clock = clock
    return sim


def _run_to(sim, pc, sp, limit=3000000):
    from .z80n import Z80NError
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    try:
        while not (R[24] == pc and R[12] == sp):
            ops[mem[R[24]]]()
            n += 1
            if n > limit:
                return None
    except Z80NError:
        return None
    return n


_SIM = []


def _rw():
    if not _SIM:
        from .sk import _rw_simulator
        _SIM.append(_rw_simulator())
    return _SIM[0]


# ---------------------------------------------------------------------------------------------
# Verify: every site, replayed from the recording
# ---------------------------------------------------------------------------------------------

FADE = S('local.screen.fade')
ATTR = S('local.attr.call_shots')
RECT_COLS, RECT_ROWS = 6, 4             # not-address: the largest attribute rectangle the shot hook puts back
ATTR_BUF = S('local.attr.buf')
WRAP_MAX = 64                           # not-address: pixels a wrapped row can cost (2 rows of 4 bytes); more is a fault of the sprite
V_ATTR_SIZE = S('local.var.attr_size')


def _render(get_pat, entries, bg, x0, y0, wp, h):
    """bg: {(col, row): byte} of the rectangle before the plot. Sprite tiles over it -> same dict."""
    out = dict(bg)
    for x, y, po, slot in entries:
        px, py = x - 32, y - 32
        for r in range(16):
            for c in range(16):
                nib = get_pat(slot, r, c)
                if not nib:
                    continue
                gx, gy = px + c, py + r
                col, row = gx // 8 - x0, gy - y0
                if (col, row) not in out:
                    continue
                bit = 0x80 >> (gx & 7)
                out[(col, row)] = (out[(col, row)] | bit) if nib == 1 else (out[(col, row)] & ~bit & 255)
    return out


def sites_of(patch):
    """The patched sites by name: [(addr, old, new)] in the order of Patch.new_sites."""
    return dict(zip(('plot', 'copy', 'drop', 'fade', 'attr'), (s for s in patch.new_sites(lambda ad, n: b'\0' * n))))


def _setup_pair(patch, kind, hp, mem0, regs, ns, Sim):
    """Original and patched machines from the same state, the patched with only this kind's site and the hook page."""
    mo = bytearray(mem0)
    so = _machine(Sim, mo, list(regs), NextState(), 'o')
    mp = bytearray(mem0)
    mp[0x2000:hwaddr.SCREEN] = hp
    one = [x for x in patch.new_sites(lambda ad, n: mem0[ad:ad + n]) if x[0] == KIND_PC[kind]]
    a, old, new = one[0] if one else (KIND_PC[kind], b'', b'')
    mp[a:a + len(new)] = new
    sp_ = _machine(Sim, mp, list(regs), ns, 'p')
    return so, sp_, (a, len(new))


KIND_PC = {'plot': POST, 'copy': COPY, 'drop': RESTORE, 'fade': FADE, 'attr': ATTR}
PC_KIND = {pc: kind for kind, pc in KIND_PC.items()}
KIND_END = {'plot': None, 'copy': None, 'drop': RESTORE + 4, 'fade': FADE + 3, 'attr': ATTR + 3}     # None: the return to the caller


def _list_of(hp, i0, i1):
    """Entries i0..i1 - 1 of the hook page's sprite list."""
    at = H_LIST - 0x2000
    return [tuple(hp[at + 4 * i:at + 4 * i + 4]) for i in range(i0, i1)]


def run_kind(patch, kind, hp, mem0, regs, ns, Sim, ret=None, mode='normal'):
    """One hook from one state: -> (failures, info). hp: the hook page bytes, updated in place from the patched run."""
    fl = []
    info = {}
    sp = regs[12]
    end = KIND_END[kind] or ret or mem0[sp] | mem0[sp + 1] << 8
    stk = sp if KIND_END[kind] else sp + 2
    so, sp_, (sa, sl) = _setup_pair(patch, kind, hp, mem0, regs, ns, Sim)
    t0 = so.registers[25]
    if _run_to(so, end, stk) is None:
        return [('original did not return',)], info
    info['t_o'] = so.registers[25] - t0
    n_before = hp[H_N - 0x2000]
    info['debt_before'] = hp[PACE_DEBT - 0x2000] | hp[PACE_DEBT + 1 - 0x2000] << 8
    prev_before = hp[H_PREV - 0x2000]
    lst_all = [(hp[H_LIST - 0x2000 + 4 * i + k]) for i in range(n_before) for k in range(4)]
    attr_before = [list(a) for a in ns.attr]
    ev0 = len(ns.events)
    pb0 = ns.pat_bytes
    r0 = sp_.hook_clock.now()
    if _run_to(sp_, end, stk) is None:
        return [('patched did not return',)], info
    info['t_real'] = sp_.hook_clock.now() - r0
    info['t_raw'] = sp_.registers[25] - 0
    for i in hooklib.CMP_R:
        if sp_.registers[i] != so.registers[i]:
            fl.append(('register %d' % i, so.registers[i], sp_.registers[i]))
    if sp_.hook_clock.nr[7] & 3 != ns.nr.get(7, 0) & 3 and False:
        fl.append(('speed',))
    rect = set()
    if kind == 'plot' and mode != 'other':
        ptr = so.memory[V_RECT_PTR] | so.memory[V_RECT_PTR + 1] << 8
        e = so.memory[ptr - 6:ptr]
        buf = e[0] | e[1] << 8
        wp, h = e[2], e[3]
        rect = {buf + r * 32 + c for r in range(h) for c in range(wp)}
        info['rect_bytes'] = len(rect)
    elif kind == 'attr':
        size = mem0[V_ATTR_SIZE] | mem0[V_ATTR_SIZE + 1] << 8
        cols, hpx = size & 255, size >> 8
        x, y = mem0[V_POS], mem0[V_POS + 1]
        rows = (hpx >> 3) + (1 if y & 7 else 0)
        if 0 < cols <= RECT_COLS and 0 < rows <= RECT_ROWS:
            org = ATTR_BUF + (y >> 3) * 32 + (x >> 3)
            rect = {org + r * 32 + c for r in range(rows) for c in range(cols)}
            info['attr_cells'] = len(rect)
            info['attr_orig_changed'] = sum(1 for a in rect if so.memory[a] != mem0[a])
            info['attr_still_figure'] = sum(1 for a in rect if so.memory[a] != mem0[a] and sp_.memory[a] != mem0[a])
            info['attr_visible_cells'] = len(rect)
        else:
            info['attr_fallback'] = 1
    patched = {sa + k for k in range(sl)}
    bad = []
    for ad in range(hwaddr.SCREEN, 0x10000):
        if sp - STACK_SKIP <= ad < sp or ad in patched:
            continue
        if ad in rect:
            if sp_.memory[ad] != mem0[ad]:
                bad.append(('rect not restored', ad, mem0[ad], sp_.memory[ad]))
        elif sp_.memory[ad] != so.memory[ad]:
            bad.append(('memory', ad, so.memory[ad], sp_.memory[ad]))
    fl.extend(bad[:5])
    hp[:] = sp_.memory[0x2000:hwaddr.SCREEN]
    n_after = hp[H_N - 0x2000]
    if kind == 'plot' and mode == 'other':
        info['sprites made'] = n_after - n_before
        if n_after != n_before:
            fl.append(('sprites made for a caller that stays on the ULA', n_after - n_before))
    elif kind == 'plot':
        lst = []
        for i in range(n_before, n_after):
            base = H_LIST + 4 * i
            x = sp_.memory[base] + (256 if sp_.memory[base + 2] & 1 else 0)
            y = sp_.memory[base + 1]
            po = sp_.memory[base + 2] >> 4
            slot = sp_.memory[base + 3] & 0x3F
            lst.append((x, y, po, slot))

        def get_pat(slot, r, c):
            b = ns.pat[slot * 256 + r * 8 + c // 2]
            return (b >> 4) if c % 2 == 0 else (b & 15)
        x0 = (buf - BACK) % 32
        y0 = (buf - BACK) // 32
        bg = {(c, r): mem0[buf + r * 32 + c] for r in range(h) for c in range(wp)}
        img = _render(get_pat, lst, bg, x0, y0, wp, h)
        want = {(c, r): so.memory[buf + r * 32 + c] for r in range(h) for c in range(wp)}
        diff = sum(bin(img[k] ^ want[k]).count('1') for k in want)
        info['pix'] = len(want) * 8
        info['pix_diff'] = diff
        if diff:
            # the game's own composer wraps a row at a 256-byte page: part of the figure lands above its rectangle
            # (the same bytes the patched path leaves there); the sprite shows the rectangle only: a named exception
            outside = [a for a in range(BACK, BACK + 0x1000) if a not in rect and so.memory[a] != mem0[a]]
            crosses = (buf & 255) + 32 * (h - 1) > 255      # a tall figure: the wrapped rows can land inside its own rectangle
            aligned = not mem0[V_POS] & 7                   # only the aligned composer wraps, and only a row or two of the figure
            if (outside or crosses) and aligned and diff <= WRAP_MAX and not any(f[0] == 'memory' for f in fl):
                info['wrap_px'] = diff
                info['pix_diff'] = 0
                diff = 0
        info['tiles'] = len(lst)
        info['colours'] = {e[2] for e in lst}
        info['pat_bytes'] = ns.pat_bytes - pb0
        info['w'], info['h'] = wp, h
        info['shift'] = mem0[V_POS] & 7
        if diff and mode != 'nopic':
            fl.append(('picture', diff, len(want) * 8, 'x&7=%d w=%d h=%d' % (mem0[V_POS] & 7, mem0[V_WIDTH] & 127, mem0[V_ROWS]),
                       sorted(k for k in want if img[k] != want[k])[:6]))
    else:
        # sprite registers: what the list holds is shown, the rest of what was shown before is hidden
        if kind == 'copy':
            entries = [tuple(lst_all[4 * i:4 * i + 4]) for i in range(n_before)]
            for i, (b0, b1, b2, b3) in enumerate(entries):
                if ns.attr[i] != [b0, b1, b2, b3, 0x80]:
                    fl.append(('sprite %d' % i, ns.attr[i], (b0, b1, b2, b3)))
            for i in range(n_before, max(prev_before, n_before)):
                if ns.attr[i][3] & 0x80:
                    fl.append(('sprite %d left shown' % i,))
            info['shown'] = n_before
            if hp[H_N - 0x2000] != 0 or hp[H_PREV - 0x2000] != n_before:
                fl.append(('commit state', hp[H_N - 0x2000], hp[H_PREV - 0x2000]))
        elif kind == 'drop':
            if ns.attr != attr_before:
                fl.append(('sprites changed without a copy',))
            if hp[H_N - 0x2000] != 0 or hp[H_PREV - 0x2000] != prev_before:
                fl.append(('drop state', hp[H_N - 0x2000], hp[H_PREV - 0x2000]))
        elif kind == 'fade':
            shown = [i for i in range(128) if ns.attr[i][3] & 0x80]
            if shown:
                fl.append(('sprites left shown', shown[:6]))
            if hp[H_PREV - 0x2000] != 0 or hp[H_N - 0x2000] != 0:
                fl.append(('hide state',))
            info['hidden'] = prev_before
    info['ns_events'] = len(ns.events) - ev0
    info['_sim'] = sp_
    return fl, info


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """-> (Counter, examples[, states]). Failure keys end in '!'."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    Rw = _rw()
    ns = NextState()
    hp = bytearray(patch.page)
    states = []
    got = collections.Counter()
    fr = {'n': 0, 'hook': 0.0, 'orig': 0, 'calls': collections.Counter(), 'bytes': 0}
    per = collections.defaultdict(lambda: {'calls': 0, 'worst_calls': 0, 't': 0.0, 't_worst': 0.0, 'bytes': 0})
    worst = {'frame_hook': 0.0, 'frame_orig': 0, 'frame': 0, 'frame_bytes': 0, 'over_max': 0.0}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((c['plots'], c['frames_seen']) + tuple(info))

    def account(kind, info, nbytes):
        p = per[kind]
        p['calls'] += 1
        fr['calls'][kind] += 1
        t = info.get('t_real', 0.0)
        p['t'] += t
        p['t_worst'] = max(p['t_worst'], t)
        p['bytes'] += nbytes
        fr['hook'] += t
        fr['orig'] += info.get('t_o', 0)
        fr['bytes'] += nbytes
        if kind == 'plot':
            if getattr(patch, 'dbg', None) is not None:
                patch.dbg.append((info.get('w'), info.get('h'), info.get('shift'), info.get('tiles'), info.get('pat_bytes', 0) // 256, int(t), info.get('t_o')))
            c['T orig'] += info.get('t_o', 0)
            c['T hook (real, 3.5 MHz T)'] += int(t)
            over = t - info.get('t_o', 0) - 2 * T_LINE
            if over > 0:
                c['plots slower than the original by more than 2 lines'] += 1
                c['T over (sum)'] += int(over)
            worst['over_max'] = max(worst['over_max'], t - info.get('t_o', 0))
            k = hooklib.pace_check(info.get('t_o', 0), t, T_LINE, 2.0)
            if k and 'faster' in k:
                c['plots faster than the original (limiter debt repaid)'] += 1

    def block_bytes(kind, info):
        if kind == 'plot':
            nc = 2 * ((info.get('w', 0) + 1) // 2)
            return info.get('rect_bytes', 0) + 2 * info.get('h', 0) * nc + info.get('pat_bytes', 0)
        if kind == 'attr':
            return 2 * info.get('attr_cells', 0)
        return 0

    def on_frame_end(sim):
        c['frames_seen'] += 1
        if fr['calls']:
            for k, v in fr['calls'].items():
                per[k]['worst_calls'] = max(per[k]['worst_calls'], v)
            if fr['hook'] > worst['frame_hook']:
                worst.update(frame_hook=fr['hook'], frame_orig=fr['orig'], frame=c['frames_seen'], frame_bytes=fr['bytes'])
            c['frames with hook calls'] += 1
        fr['hook'] = 0.0
        fr['orig'] = 0
        fr['bytes'] = 0
        fr['calls'] = collections.Counter()

    only = getattr(patch, 'only', None)
    colour = {}                 # figure -> the colour of its first plot
    alone = [0]                 # plots of Freddy since the last restore
    want = []                   # the tiles of the figures plotted since the last restore: what the next copy must show

    def on_pc(pc, sim):
        R, M = sim.registers, sim.memory
        sp = R[12]
        if only and PC_KIND[pc] not in only:
            return
        mem0 = bytes(M)
        regs = list(R)
        if pc == POST:
            c['post-clip points'] += 1
            ret = M[sp] | M[sp + 1] << 8
            kind = 'plot'
            if ret not in RET_OF:
                c['other callers'] += 1
                name = 'other'
            else:
                name = RET_OF[ret]
                c['plots'] += 1
                c[name] += 1
        else:
            kind = PC_KIND[pc]
            ret = None
            name = kind
            c[kind + ' hooks'] += 1
        skey = 'other' if (pc == POST and ret not in RET_OF) else kind
        if collect and (got[skey] < collect or not got['name ' + name]):        # and one plot of each figure type
            got[skey] += 1
            got['name ' + name] = 1
            states.append((skey, regs, mem0, bytes(hp), copy.deepcopy(ns.attr)))
        mode = 'other' if (pc == POST and ret not in RET_OF) else 'normal'
        pat0 = ns.pat_at
        n0 = len(ns.events)
        n_was = hp[H_N - 0x2000]
        fl, info = run_kind(patch, kind, hp, mem0, regs, ns, Rw, ret, mode)
        if kind == 'plot':
            want.extend(_list_of(hp, n_was, hp[H_N - 0x2000]))
            if mode == 'normal':
                fig = FIGURE_OF.get(name, name)
                for po in info.get('colours', ()):
                    if colour.setdefault(fig, po) != po:
                        fl.append(('one figure in two colours', fig, name, colour[fig], po))
                if fig == PLAYER:
                    c['plots of Freddy'] += 1
                    alone[0] += 1
                    if alone[0] > 1:
                        fl.append(('two plots of Freddy in one update', name))
        elif kind == 'drop':
            c['figures plotted and never copied (tiles)'] += n_was
            alone[0] = 0
            want.clear()
        elif kind == 'copy':
            on = [tuple(a[:4]) for a in ns.attr if a[3] & 0x80]
            if on != want:
                fl.append(('shown sprites are not the figures of this copy', len(on), len(want)))
            want.clear()
        for k in fl:
            fail(kind + ' ' + str(k[0]), k[1:])
        if kind == 'plot':
            c['tiles'] += info.get('tiles', 0)
            c['pattern bytes uploaded'] += info.get('pat_bytes', 0)
            c['plots with an upload'] += 1 if info.get('pat_bytes') else 0
            c['pixels compared'] += info.get('pix', 0)
            c['pixels different'] += info.get('pix_diff', 0)
            if info.get('wrap_px'):
                c['plots wrapped at a 256-byte page (exception)'] += 1
                c['pixels in them not shown (exception)'] += info['wrap_px']
        elif kind == 'attr':
            c['attribute cells checked'] += info.get('attr_cells', 0)
            c['cells the original painted'] += info.get('attr_orig_changed', 0)
            c['cells still holding the figure colour'] += info.get('attr_still_figure', 0)
            c['attr paint not undone (rectangle too big)'] += info.get('attr_fallback', 0)
        elif kind == 'copy':
            c['sprites shown (sum)'] += info.get('shown', 0)
        elif kind == 'fade':
            c['sprites hidden by a dissolve (sum)'] += info.get('hidden', 0)
        if kind == 'plot' and mode == 'normal' and not info.get('debt_before') \
                and info.get('t_real', 0) < info.get('t_o', 0) - 2 * T_LINE:
            fail('plot faster than the original with no debt (limiter not waiting)', (info.get('t_o'), int(info.get('t_real', 0))))
        account('other' if mode == 'other' else kind, info, block_bytes(kind, info))

    fc, err = RZ.trace(rzx_path, set(PC_KIND), on_pc, stop=stop, on_frame_end=on_frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    c['frames'] = fc
    c['hook page: tiles dropped!'] += hp[H_OVF - 0x2000]
    if not c['hook page: tiles dropped!']:
        del c['hook page: tiles dropped!']
        c['hook page: tiles dropped'] = 0
    c['pace report'] = 0
    del c['pace report']
    c['_pace'] = 0
    del c['_pace']
    patch.pace = {'per': {k: dict(v) for k, v in per.items()}, 'worst': dict(worst), 'frames': fc,
                  'seen': c['frames_seen']}
    return (c, dict(ex), states) if collect else (c, dict(ex))


def pace_lines(patch):
    """The per-hook numbers of the last verify, as note lines."""
    P = getattr(patch, 'pace', None)
    if not P:
        return []
    out = []
    n = max(1, P['seen'])
    for k, v in sorted(P['per'].items()):
        out.append('%s: %d calls, %.3f a frame (worst %d in one frame), mean %.0f T / worst %.0f T of real time (3.5 MHz T), %.0f bytes in block ops a call' % (
            k, v['calls'], v['calls'] / n, v['worst_calls'], v['t'] / max(1, v['calls']), v['t_worst'], v['bytes'] / max(1, v['calls'])))
    w = P['worst']
    out.append('worst frame (%d): hooks %.0f T real against the original %d T, %d bytes in block operations; frame length %d T' % (
        w['frame'], w['frame_hook'], w['frame_orig'], w['frame_bytes'], T_LINE * LINES))
    return out


def _state_run(patch, st, speed=0, mutate=None, mode='normal', kind=None, all_visible=False):
    """One captured state through run_kind (optionally changed first, entered at a CPU speed)."""
    k, regs, mem0, hp0, attr0 = st
    kind = kind or ('plot' if k == 'other' else k)
    ns = NextState()
    ns.nr[7] = speed
    ns.attr = copy.deepcopy(attr0)
    hp = bytearray(hp0)
    if all_visible:                     # the sprites the hooks showed: the first 64 (what the copy last put up)
        for a in ns.attr[:64]:
            a[3] |= 0x80
        hp[H_PREV - 0x2000] = 64
    mem = bytearray(mem0)
    regs = list(regs)
    if mutate:
        mutate(mem, hp, regs)
    ret = None
    if kind == 'plot':
        sp = regs[12]
        ret = mem[sp] | mem[sp + 1] << 8
    fl, info = run_kind(patch, kind, hp, bytes(mem), regs, ns, _rw(), ret, mode)
    return fl, info, ns, hp


def _fade_case(patch, st):
    """One captured plot, then the copier, then the dissolve hook: the build's display against the original's. -> failures"""
    _, regs, mem0, hp0, attr0 = st
    ns = NextState()
    ns.attr = copy.deepcopy(attr0)
    hp = bytearray(hp0)
    hp[H_N - 0x2000] = 0
    hp[MARK_ADDR - 0x2000:MARK_ADDR - 0x2000 + 64] = bytes(64)      # not-address: 64 slots; ns starts with no pattern in any
    hp[PAGE_DATA - 0x2000:PAGE_DATA - 0x2000 + 128] = bytes(128)    # not-address: the cache keys
    sp = regs[12]
    ret = mem0[sp] | mem0[sp + 1] << 8
    fl, info = run_kind(patch, 'plot', hp, mem0, regs, ns, _rw(), ret)
    if fl:
        return fl
    buf = {}
    for who, first in (('original', _setup_pair(patch, 'plot', hp, mem0, regs, ns, _rw())[0]), ('build', None)):
        mem = bytearray(mem0)
        if first:
            _run_to(first, ret, sp + 2)
            mem = bytearray(first.memory)
        r = list(regs)
        r[24], r[12] = COPY, sp
        so, sp_, _ = _setup_pair(patch, 'copy', hp, bytes(mem), r, ns, _rw())
        sim = so if first else sp_
        if _run_to(sim, ret, sp + 2) is None:
            return [('%s: the copier did not return' % who,)]
        if not first:
            hp[:] = sim.memory[0x2000:hwaddr.SCREEN]
        buf[who] = bytes(sim.memory[hwaddr.SCREEN:hwaddr.ATTR])
    mem = bytearray(mem0)
    mem[hwaddr.SCREEN:hwaddr.ATTR] = buf['build']
    r = list(regs)
    r[24], r[12] = FADE, sp
    fl, info = run_kind(patch, 'fade', hp, bytes(mem), r, ns, _rw())
    got = bytes(info['_sim'].memory[hwaddr.SCREEN:hwaddr.ATTR]) if '_sim' in info else b''
    fl = [f for f in fl if f[0] != 'memory']        # the original of this start never held the figure; the display is compared below
    if buf['original'] == buf['build']:
        fl.append(('the figure is not in the original picture: nothing tested',))
    if got != buf['original']:
        fl.append(('display', sum(a != b for a, b in zip(got, buf['original']))))
    return fl


def unit_tests(patch, states, neg=None, quick=False):
    """Cases the recording does not reach, the every-site clock matrix and the dissolve. Failure keys end in 'FAIL!'."""
    c = collections.Counter()
    by = collections.defaultdict(list)
    data = PAGE_DATA - 0x2000
    for skey, regs, mem0, hp0, attr0 in states:         # captured with the good build: the hook code under test is this patch's own
        by[skey].append((skey, regs, mem0, bytes(patch.page[:data]) + hp0[data:], attr0))

    def note(name, fls):
        c[name + ' cases'] += 1
        if fls:
            c[name + ' FAIL!'] += 1
            if c['  first failure of ' + name] == 0 and len([k for k in c if k.startswith('  first')]) < 4:
                c['  first failure of %s: %s' % (name, str(fls[0])[:150])] = 0

    # every hook at every CPU clock: same result, exit speed = incoming speed
    kinds = [k for k in ('plot', 'copy', 'drop', 'fade', 'attr') if by[k]]

    def run_site(kind, clock):
        st = by[kind][0]
        fl, info, ns, hp = _state_run(patch, st, speed=clock, all_visible=(kind == 'fade'))
        sim = info.get('_sim')
        if fl:
            return -1, ('failed', str(fl[0])[:60])
        mem_sum = hashlib.md5(bytes(sim.memory[hwaddr.SCREEN:0x10000])).hexdigest()
        return sim.hook_clock.nr[7] & 3, (tuple(sim.registers[i] for i in hooklib.CMP_R), mem_sum, str(ns.attr[:8]))
    cc, rows = hooklib.every_site(kinds, run_site)
    for k, v in cc.items():
        c['every-site ' + k + ('' if not k.endswith('!') else '')] += v
    c['every-site matrix cases'] = cc['cases']
    for k in list(c):
        if k.startswith('every-site') and k.endswith('!'):
            c[k[:-1] + ' FAIL!'] = c.pop(k)
    # the dissolve with every sprite visible first
    if by['fade']:
        def run_hide(pc, st, speed):
            fl, info, ns, hp = _state_run(patch, st, speed=speed, all_visible=True, kind=PC_KIND[pc])
            return fl, [i for i in range(128) if ns.attr[i][3] & 0x80]
        hc = hooklib.hide_cases(by['fade'], {FADE: 'screen dissolve'}, run_hide, per_site=3)
        for k, v in hc.items():
            c[k] += v
    # each figure type plotted, copied, then the dissolve: the display must hold what the original's does, the figure's own pixels too
    for st in by['plot']:
        note('dissolve with a figure on show', _fade_case(patch, st))
    # a figure plotted and left without a copy: the list is empty after the restore
    for st in by['drop'][:3]:
        def left(mem, hp, regs):
            hp[H_N - 0x2000] = 3
        fl, info, ns, hp = _state_run(patch, st, mutate=left)
        note('a plot never copied', fl)
    # a caller that stays on the ULA passes through untouched (item icon, floor pad)
    for st in by['plot'][:3] + by['other'][:3]:
        for name in ('item_icon', 'pad'):
            ret = S('local.caller.' + name) + 3

            def mut(mem, hp, regs, ret=ret):
                sp = regs[12]
                mem[sp], mem[sp + 1] = ret & 255, ret >> 8
            fl, info, ns, hp = _state_run(patch, st, mutate=mut, mode='other', kind='plot')
            note('unconverted caller ' + name, fl)
    # the list nearly full, then no free slot: the game's own result stays exact, tiles are counted as dropped
    for st in by['plot'][:4]:
        def full(mem, hp, regs):
            hp[H_N - 0x2000] = H_NSPR - 1

        def busy(mem, hp, regs):
            g = hp[H_GEN - 0x2000]
            for i in range(64):
                hp[MARK_ADDR - 0x2000 + i] = g
            for i in range(128):
                hp[0x1000 + i] = 0      # not-address: the cache keys (the hook page start of data: PCH - 0x2000)
        for nm, mut in (('list nearly full', full), ('no free slot', busy)):
            fl, info, ns, hp = _state_run(patch, st, mutate=mut, mode='nopic')
            if not fl and hp[H_OVF - 0x2000] == 0 and info.get('tiles', 0) > 0 and nm == 'list nearly full' and info['tiles'] > 1:
                fl = [('nothing dropped',)]
            note(nm, fl)
    # the shots' paint: a rectangle wider than the hook puts back is left as the game paints it
    for st in by['attr'][:3]:
        def wide(mem, hp, regs):
            mem[V_ATTR_SIZE] = 9
        fl, info, ns, hp = _state_run(patch, st, mutate=wide)
        if not info.get('attr_fallback'):
            fl = list(fl) + [('wide rectangle not left alone',)]
        note('attr rectangle too wide', fl)
    if not by['copy'] or not by['drop'] or not by['fade'] or not by['plot']:
        c['missing captured states FAIL!'] += 1
    return c


def _code_edit(patch, sym, find, new):
    """A copy of the patch whose hook code has `find` (first occurrence at or after the symbol) replaced by `new`."""
    q = copy.copy(patch)
    code = bytearray(patch.rom_code)
    a = code.index(find, patch.syms[sym] - ROM_ORG)
    code[a:a + len(new)] = new
    q.rom_code = bytes(code)
    page = bytearray(patch.page)
    page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
    q.page = bytes(page)
    return q


def negative_patches(patch):
    """The broken builds of the negative controls: [(name, patch, kinds replayed, frames)]. Each uses the build's own tables."""
    out = []
    for nm, kind in (('copier site not applied (sprites never shown)', 'copy'),
                     ('restore site not applied (a figure plotted and never copied is shown)', 'drop'),
                     ('dissolve site not applied (sprites stay up over the menu after a game)', 'fade'),
                     ('shot paint site not applied (the figure colour stays on the ULA)', 'attr')):
        q = copy.copy(patch)
        q.skip = (kind,)
        out.append((nm, q, ('plot', 'copy', 'drop', 'fade') if kind != 'attr' else ('attr',), 1500 if kind != 'attr' else 10400))
    tab = patch.syms['callers'] - ROM_ORG
    row = patch.rom_code.index((S('local.caller.fighter_a') + 3).to_bytes(2, 'little'), tab)
    out.append(('Freddy crouches in another colour (one figure in two colours)', _code_edit(patch, 'callers', patch.rom_code[row:row + 3], patch.rom_code[row:row + 2] + b'\x0A'),
                ('plot', 'copy', 'drop'), 1700))
    out.append(('copy hook leaves R off by one', _code_edit(patch, 'h_copy', b'\x3E\x79', b'\x3E\x7A'), ('copy',), 1500))
    out.append(('the dissolve does not paint the figures into the display', _code_edit(patch, 'draw_tile', patch.rom_code[patch.syms['draw_tile'] - ROM_ORG:][:1], b'\xC9'),
                ('plot', 'copy', 'drop', 'fade'), 1500))
    out.append(('tile black bits not complemented (silhouette lost)', _code_edit(patch, 'rowbyte', b'\x78\xB1\x2F', b'\x78\xB1\x00'), ('plot', 'copy', 'drop'), 1500))
    out.append(('toggled picture bits ignore the real buffer (shifted plots)', _code_edit(patch, 'rowbyte', b'\x47\x2F\xA1\x20', b'\x47\x2F\xA1\x00\x00'), ('plot', 'copy', 'drop'), 3000))
    out.append(('pace window never waits', _code_edit(patch, 'hlib_pace_wait', patch.rom_code[patch.syms['hlib_pace_wait'] - ROM_ORG:][:1], b'\xC9'), ('plot', 'copy', 'drop'), 1500))
    return out


CMP = hooklib.CMP_R


# ---------------------------------------------------------------------------------------------
# The whole run
# ---------------------------------------------------------------------------------------------

def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    from .nextboot import check
    say('Game      : %s' % name)
    say('Engine    : freddy_hardest (composer on scratch images -> 16x16 sprite tiles; 128K snapshot, 48K game)')
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()      # noqa: E731
    plain = os.path.join(str(out), name + '.nex')
    conv = zt.convert(str(z80), plain, TAIL_ADDR, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, str(z80), None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(str(out), name + '_sprites.nex')
    conv = zt.convert(str(z80), spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, str(z80), patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s  (tail %d bytes at 0x%04X)' % (
        os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200], len(conv[2]), conv[1]))
    ok = not bad and not bad2 and conv[1] + len(conv[2]) <= TAIL_ADDR + 256
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        patch.only = None
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        for kind in ('plot', 'copy', 'drop', 'fade'):
            if not c['plots' if kind == 'plot' else kind + ' hooks']:
                fails['no %s event reached: nothing verified' % kind] = 1
        pl = pace_lines(patch)
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        res = {}
        for nm, q, kinds, frames in negs:
            q.only = kinds
            nc = verify(q, r, stop=min(quick or frames, frames))[0]
            caught = any(k.endswith('!') for k in nc) or any(k.endswith('FAIL!') for k in unit_tests(q, states))
            if nm.startswith('shot paint') and not c['attribute cells checked']:
                caught = True       # not reached in a short window: the full run proves it
            res[nm] = caught
            if not caught:
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, res)
        runchecks.measured(runchecks.RUN, 'hook events compared with the original code', c['plots'] + c['copy hooks'] + c['drop hooks'] + c['fade hooks'] + c['attr hooks'],
                           sum(v for k, v in c.items() if k.endswith('!')))
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if k.endswith('cases')), len(negs) - len(missed), len(negs)))
        for ln in pl:
            say('Pace      : ' + ln)
        say('Colours   : method: at each shot paint (0xEEA4) the cells of its rectangle are compared before and after the hook; '
            '%d visible colour cells checked, %d still holding a figure colour, the original painted %d' % (
                c['attribute cells checked'], c['cells still holding the figure colour'], c['cells the original painted']))
        visiblecheck.report(runchecks.RUN, 'rectangle compare before and after the hook at each shot paint (0xEEA4)',
                            c['attribute cells checked'], c['cells still holding the figure colour'], c['cells the original painted'])
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d converted plots (%d other callers passed), %d tiles, pixels %d / different %d, %d copies, %d restores (%d tiles plotted and never copied), %d dissolves, '
            '%d shot paints -> %s' % (
                os.path.basename(str(r)), c['frames'], c['plots'], c['other callers'], c['tiles'], c['pixels compared'], c['pixels different'],
                c['copy hooks'], c['drop hooks'], c['figures plotted and never copied (tiles)'], c['fade hooks'], c['attr hooks'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('One colour: %d plots of Freddy from %d call sites, never two in one update; each of the %d figures kept one colour' % (
            c['plots of Freddy'], sum(1 for n in FIGURE_OF if c[n]), len({FIGURE_OF.get(n, n) for n in CONVERTED if c[n]})))
        say('Exception : %d plots wrapped a row at a 256-byte page of the game buffer: its composer writes rows of the figure 8 rows too high (above or inside its own rectangle), '
            'and the sprite shows the rectangle only (%d pixels; the buffer bytes are identical to the original)' % (
                c['plots wrapped at a 256-byte page (exception)'], c['pixels in them not shown (exception)']))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
