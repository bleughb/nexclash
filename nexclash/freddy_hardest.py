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

from . import enginekit, hooklib, hwaddr, runchecks, sitetable
from .detectors import is_freddy_hardest   # noqa: F401  (the engine's detector lives with the others)

ENGINE = 'freddy_hardest'
T = sitetable.load(ENGINE)
S = T.site

ROM_ORG = 0x22D0                # not-address: where the hook page's code starts (above local.rom.free_from)
PAGE_DATA = 0x3000              # not-address: from here the hook page holds scratch, tables and state (zero at start)
ALT_PAGE = 24
TAIL_ADDR = hwaddr.PRINTER_BUFFER
POST = S('local.plot.postclip')
RESTORE = S('local.restore.entry')
BACK = S('local.buf.back')
V_WIDTH, V_ROWS, V_POS = S('local.var.width'), S('local.var.rows'), S('local.var.pos')
V_RECT_PTR = S('local.var.rect_ptr')
SETUP = S('local.setup_call')
# the callers the hook turns into sprites (CALL site names in the table); item_icon and pad stay on the ULA
CONVERTED = ('freddy_main', 'freddy_pose2', 'fighter_a', 'fighter_b', 'fighter_c', 'bursts', 'aliens', 'gun_slab',
             'wedge', 'npc', 'dots', 'explosion', 'ship')
RET_OF = {S('local.caller.' + n) + 3: n for n in CONVERTED}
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
H_N, H_GEN, H_PO, H_OVF, H_CNT, H_PREV, H_LIST, H_NSPR = _asm_equ('V_N', 'V_GEN', 'V_PO', 'V_OVF', 'V_CNT', 'V_PREV', 'LIST', 'NSPR')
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
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        page = bytearray(rom48()[0x2000:0x4000])      # not-address: the upper 8K of ROM 0, the alt ROM page
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        page[PAGE_DATA - 0x2000:] = bytes(0x4000 - PAGE_DATA)     # scratch, tables and state start at zero
        self.page = bytes(page)
        self.sites = []
        self.extra_banks = {}

    def new_sites(self, ram_of):
        """(address, old bytes, new bytes) from a reader of the unpatched bytes."""
        return [(POST, ram_of(POST, 3), b'\xCD' + self.syms['h_plot'].to_bytes(2, 'little')),
                (RESTORE, ram_of(RESTORE, 4), b'\xCD' + self.syms['h_commit'].to_bytes(2, 'little') + b'\x00')]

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
        self.pal = {}
        self.pal_i = 0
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
        else:
            self.events.append(('out', port, val))


def _machine(Sim, mem, regs, ns, slot='o'):
    """A simulator on `mem` with the Next as a hook sees it (NextReg 7, the sprite registers and the pattern port into ns)."""
    from .simpool import machine
    from . import z80n
    sim = machine(Sim, mem, regs, slot)
    clock = hooklib.NextModel(sim, speed=ns.nr.get(7, 0))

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

    def nr(reg, value):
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
# Verify (B1: the post-clip hook)
# ---------------------------------------------------------------------------------------------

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


def event(patch, hp, get, regs, ns, Sim, ret):
    """One converted post-clip point. -> (failures, info). hp: the hook page bytes (state carried between events)."""
    fl = []
    info = {}
    sp = regs[12]
    mem0 = bytes(get(a) for a in range(65536)) if not isinstance(get, (bytes, bytearray)) else bytes(get)
    # original
    mo = bytearray(mem0)
    so = _machine(Sim, mo, list(regs), NextState(), 'o')
    t0 = so.registers[25]
    if _run_to(so, ret, sp + 2) is None:
        return [('original did not return',)], info
    info['t_o'] = so.registers[25] - t0
    # patched
    mp = bytearray(mem0)
    mp[0x2000:0x4000] = hp
    a, old, new = patch.new_sites(lambda ad, n: mem0[ad:ad + n])[0]
    mp[a:a + len(new)] = new
    sp_ = _machine(Sim, mp, list(regs), ns, 'p')
    n0 = len(ns.events)
    t1 = sp_.registers[25]
    if _run_to(sp_, ret, sp + 2) is None:
        return [('patched did not return',)], info
    info['t_p'] = sp_.registers[25] - t1
    for i in hooklib.CMP_R:
        if sp_.registers[i] != so.registers[i]:
            fl.append(('register %d' % i, so.registers[i], sp_.registers[i]))
    # the rect the plot saved: last entry of the rect store
    ptr = so.memory[V_RECT_PTR] | so.memory[V_RECT_PTR + 1] << 8
    e = so.memory[ptr - 6:ptr]
    buf = e[0] | e[1] << 8
    wp, h = e[2], e[3]
    rect = {buf + r * 32 + c for r in range(h) for c in range(wp)}
    bad = []
    patched = {a + k for a, _o, n in patch.new_sites(lambda ad, n: mem0[ad:ad + n]) for k in range(len(n))}
    for ad in range(0x4000, 0x10000):
        if sp - STACK_SKIP <= ad < sp or ad in patched:
            continue
        if ad in rect:
            if sp_.memory[ad] != mem0[ad]:
                bad.append(('rect not restored', ad))
        elif sp_.memory[ad] != so.memory[ad]:
            bad.append(('memory', ad, so.memory[ad], sp_.memory[ad]))
    for b in bad[:5]:
        fl.append(b)
    # picture
    n_after = sp_.memory[0x2000 + H_N - 0x2000]
    hp[:] = sp_.memory[0x2000:0x4000]
    first = info['n_before'] if 'n_before' in info else 0
    lst = []
    for i in range(first, n_after):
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
    info['tiles'] = len(lst)
    if diff:
        fl.append(('picture', diff, len(want) * 8, 'x&7=%d w=%d h=%d' % (mem0[V_POS] & 7, mem0[V_WIDTH] & 127, mem0[V_ROWS]),
                   sorted(k for k in want if img[k] != want[k])[:6]))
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

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((c['plots'],) + tuple(info))

    def on_pc(pc, sim):
        R, M = sim.registers, sim.memory
        sp = R[12]
        ret = M[sp] | M[sp + 1] << 8
        c['post-clip points'] += 1
        if ret not in RET_OF:
            c['other callers'] += 1
            return
        c['plots'] += 1
        c[RET_OF[ret]] += 1
        # stand-in for the commit between updates: the list starts again, the generation moves on
        hp[H_N - 0x2000] = 0
        hp[H_GEN - 0x2000] = (hp[H_GEN - 0x2000] + 1) & 255 or 1
        if collect and c['collected'] < collect:
            c['collected'] += 1
            states.append((list(R), bytes(M)))
        fl, info = event(patch, hp, M.__getitem__, list(R), ns, Rw, ret)
        c['T orig'] += info.get('t_o', 0)
        c['T hook'] += info.get('t_p', 0)
        c['tiles'] += info.get('tiles', 0)
        c['pixels compared'] += info.get('pix', 0)
        c['pixels different'] += info.get('pix_diff', 0)
        for k in fl:
            fail(str(k[0]), k[1:])

    fc, err = RZ.trace(rzx_path, {POST}, on_pc, stop=stop)
    if err:
        c['replay stopped: %s!' % err] += 1
    c['frames'] = fc
    c['hook page: tiles dropped'] = hp[H_OVF - 0x2000]
    return (c, dict(ex), states) if collect else (c, dict(ex))


def unit_tests(patch, states, neg=None, quick=False):
    """B2: cases the recording does not reach and the negative controls."""
    return collections.Counter()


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
        c, ex = verify(patch, r, stop=quick)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fails and c['plots'] > 0
        runchecks.measured(runchecks.RUN, 'post-clip points compared with the original', c['plots'], sum(fails.values()))
        say('Verify    : %s  %d frames, %d converted plots, %d tiles, pixels %d / different %d -> %s' % (
            os.path.basename(str(r)), c['frames'], c['plots'], c['tiles'], c['pixels compared'], c['pixels different'],
            'IDENTICAL' if not fails and c['plots'] else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
