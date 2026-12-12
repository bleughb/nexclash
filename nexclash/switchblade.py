"""Switchblade (Gremlin Graphics, 1991, 48K) - engine 'switchblade': the moving figures as hardware sprites over the
game's own screen (the owner-plane overlay). Facts and decisions: games/switchblade.md; hooks: asm/switchblade_hooks.asm.

The game composes each region in a work area (a page a 3-pixel column, a byte a row, bits 0-2 the pixels) - scenery
tiles, the entities, the tiles in front - and blits it to the screen. Every game byte and screen write stays the
original's. The hooks keep an owner byte beside each work-area byte (the pixels a figure drew last, and its colour),
found by running the game's own column routine on two scratch columns (filled 0 and 7); after each blit the owned ink
goes into a 4-bit figure layer, 16 x 16 cells of sprites. The fog's AND and the whole-screen clear take figure pixels
away. The verify reads the same truth independently: at each column it runs the original's own CALL on scratch pages
of a copy, and at each blit, fog and clear it compares the sprite layer with the figure pixels that truth gives.
"""
import collections
import copy
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable
from .detectors import is_switchblade      # noqa: F401  (the registry's detector)

T = sitetable.load('switchblade')
S = T.site
CODE_PAGE, ROM_PAGE, FB_PAGE = 24, 25, 26
COL_N, COL_M = S('local.entity.column'), S('local.entity.column_mirrored')
TILE, BLIT, CLEAR, FOG = S('local.tile.column'), S('local.blit.body'), S('screen.clear'), S('local.fog.and')
SCROLL_X, FIRST_PAGE, FIRST_ROW = S('local.scroll.x'), S('local.work.first_page'), S('local.work.first_row')
TYPE_AT = S('local.figure.type')
WIDTH_AT, ROWS_AT = BLIT + 4, S('local.blit.rows') + 1
OWNP = 0x30                     # the hook's owner plane in the code page (asm OWNP)
REC = {COL_N: 11, COL_M: 13}    # the entity record's page (H) on the stack at the column's CALL
SITES = {   # addr: (original, opcode, hook symbol, resume, kind, displaced instruction starts after the first)
    COL_N: ('cd0a8c', 0xCD, 'h_coln', COL_N + 3, 'entity column', ()),
    COL_M: ('cd518c', 0xCD, 'h_colm', COL_M + 3, 'entity column', ()),
    TILE: ('0602d5', 0xC3, 'h_tile', TILE + 3, 'tile column', (TILE + 2,)),
    BLIT: ('265d01', 0xC3, 'h_blit', None, 'blit', (BLIT + 2,)),
    CLEAR: ('f5cd57', 0xC3, 'h_clr', CLEAR + 4, 'clear', (CLEAR + 1,)),
    FOG: ('4c0608', 0xC3, 'h_fog', None, 'fog', (FOG + 1,)),
}
INTERIORS = {a + k: a for a, s in SITES.items() for k in (1, 2) if a + k not in s[5]}
SEQUELS = {q: a for a, s in SITES.items() for q in s[5]}
# all registers but R (12 is SP, 15 R, 25 T): the game never reads R (no LD A,R anywhere in its memory), so the
# hooks' longer runs may change it
CMP = list(range(0, 13)) + [14] + list(range(16, 25)) + [26, 27]
# design line 4: one colour a figure type (the entity record's type byte); index into the setup's palette
COLOURS = {0x24: 1, 0x2B: 2, 0x47: 3, 0x01: 4, 0x02: 4, 0x1E: 4, 0x81: 4, 0x82: 4}
COLOUR_NAMES = {1: 'bright cyan (the hero)', 2: 'bright magenta', 3: 'bright white', 4: 'bright green'}
PLANE = (OWNP - 0x20) * 256
PCOUNT = 0x17C0                  # not-address: the hook's owned-byte count by page, in the code page (asm pcount)
PAT_SIZE = 16384                 # not-address: the Next's sprite pattern memory
RAM = hwaddr.BANK_SIZE           # the game's RAM starts after the ROM
SCR = hwaddr.SCREEN
FAST = 6.5                       # 28 MHz's real factor with the read wait states (hooklib.NextModel)
FRAME_T = 69888                  # not-address: T a 48K frame
WINDOW = 500                     # frames a pace window
DEAD = 64                       # stack bytes below SP a hook may leave different (its own calls and pushes)


def load_profile():
    return enginekit.load_profile('switchblade')


class Patch:
    name = 'Switchblade: the figures as hardware sprites'
    uses_printer_buffer = True          # the game's stack is in the printer buffer (SP 0x5BFE at the start)
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, source=None):
        from .build import rom48
        self.source = str(source) if source else None
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.ven = bytes.fromhex(h['ven'])
        self.stub_extra = bytes.fromhex(h['setup'])
        lo, hi = self.syms['ven'], self.syms['ven_end']
        rom = rom48()
        if set(rom[lo:hi]) != {0xFF}:
            raise ValueError('the veneers would overwrite ROM code')
        self.slot1 = (ROM_PAGE, self.syms['regblock'])
        self.altrom = (lo, hi)
        self.ram = bytearray(8192)
        code = bytes.fromhex(h['page'])
        self.ram[:len(code)] = code
        self.ram[lo - 0x2000:hi - 0x2000] = self.ven
        self.page = bytearray(rom[0x2000:RAM])
        self.page[lo - 0x2000:hi - 0x2000] = self.ven
        self.extra_banks = {CODE_PAGE // 2: bytes(self.ram) + bytes(self.page), FB_PAGE // 2: bytes(RAM),
                            FB_PAGE // 2 + 1: bytes(RAM)}
        self.sites = [(a, bytes.fromhex(s[0]), bytes((s[1],)) + self.syms[s[2]].to_bytes(2, 'little'))
                      for a, s in SITES.items()]

    def apply(self, snap):
        if not is_switchblade(snap):
            raise ValueError('Not the supported Switchblade snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        n = RAM
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])


def build(source, destination):
    from . import z80tonex as zt
    p = Patch(source)
    zt.convert(str(source), str(destination), patch=p, quiet=True)
    return p


# ---- the machine a hook runs on ------------------------------------------------------------------------------------
class State:
    """What persists between hooks: the code page (owner plane, maps, pools), the figure layer pages, the Next's
    registers, sprite attributes and patterns."""
    def __init__(self, patch):
        self.code = bytearray(patch.ram)
        self.fb = bytearray(3 * 8192)
        self.nr = {7: 0, 0x50: 255, 0x51: 255, 0x15: 1}
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(PAT_SIZE)
        self.patp = 0
        self.sel = 0
        self.ports = []
        self.flags = collections.Counter()
        self.uploaded = set()

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def shown(self):
        return {(a[3] & 63) << 1 | (a[4] >> 6 & 1) for a in self.attr if a[3] & 0x80}

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            p = self.patp >> 7
            if p not in self.uploaded:
                self.uploaded.add(p)
                if p in self.shown():
                    self.flags['upload into a pattern on show'] += 1
            self.pat[self.patp % PAT_SIZE] = val
            self.patp = (self.patp + 1) % PAT_SIZE
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        elif port != hwaddr.PORT_NEXT_REG_DATA:
            self.ports.append((port & 0xFF, val))

    def layer(self, problems=None):
        """{(x, y): colour} the sprites show on the screen (y < 192)."""
        out = {}
        if not self.nr.get(0x15, 0) & 1:
            return out
        for a0, a1, a2, a3, a4 in self.attr:
            if not a3 & 0x80:
                continue
            if not (a3 & 0x40 and a4 & 0x80):
                if problems is not None:
                    problems.append('not a 4-bit sprite')
                continue
            x, y = a0 + (a2 & 1) * 256 - 32, a1 + (a4 & 1) * 256 - 32
            base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                for k in range(16):
                    v = self.pat[base + j * 8 + k // 2]
                    v = v >> 4 if k % 2 == 0 else v & 15
                    if v and 0 <= y + j < 192 and 0 <= x + k < 256:
                        if problems is not None and (x + k, y + j) in out:
                            problems.append('two sprites on one pixel')
                        out[(x + k, y + j)] = v
        return out


class _Ov:
    """64K view of the live memory; writes stay in ov."""
    def __init__(self, get):
        self.get, self.ov = get, {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: the alt ROM (or the code page at slot 1, a figure layer page at slot 0, as NR 0x50/0x51
    map them), the site bytes patched."""
    def __init__(self, get, patch, psite, st):
        _Ov.__init__(self, get)
        self.patch, self.psite, self.st, self.romw = patch, psite, st, 0
        self.rom = patch.rom0

    def __getitem__(self, a):
        if a < RAM:
            nr = self.st.nr
            if a >= 0x2000:
                return self.st.code[a - 0x2000] if nr.get(0x51, 255) == CODE_PAGE else self.patch.page[a - 0x2000]
            p = nr.get(0x50, 255)
            if FB_PAGE <= p < FB_PAGE + 3:
                return self.st.fb[(p - FB_PAGE) * 8192 + a]
            return self.rom[a]
        v = self.psite.get(a)
        return _Ov.__getitem__(self, a) if v is None else v

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
            return
        nr = self.st.nr
        p0 = nr.get(0x50, 255)
        if a >= 0x2000 and nr.get(0x51, 255) == CODE_PAGE:
            self.st.code[a - 0x2000] = v
        elif a < 0x2000 and FB_PAGE <= p0 < FB_PAGE + 3:
            self.st.fb[(p0 - FB_PAGE) * 8192 + a] = v
        else:
            self.romw += 1


class _Ports:
    def __init__(self, st=None):
        self.st, self.ports = st, []

    def read_port(self, regs, port):
        if self.st is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            return self.st.nr.get(self.st.sel, 0) & (3 if self.st.sel == 7 else 0xFF)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.st is not None:
            self.st.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _run(sim, stop, stop_sp=None, limit=3000000, st=None):
    """Run to stop (and stop_sp). st: the Next's state, whose NR 7 the real time follows (st.real, 3.5 MHz T;
    28 MHz instructions at FAST times their T)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    real = 0.0
    while n == 0 or R[24] != stop or (stop_sp is not None and R[12] != stop_sp):
        t = R[25]
        fast = st is not None and st.nr.get(7, 0) == 3
        ops[mem[R[24]]]()
        real += (R[25] - t) / FAST if fast else R[25] - t
        n += 1
        if n > limit:
            return False
    if st is not None:
        st.real = real
    return True


def _stop(pc, get, R):
    """Where the original's instructions at the site end: (pc, sp)."""
    resume = SITES[pc][3]
    if resume is not None:
        if pc == TILE:      # through the handler's own CALL: it writes again what the hook's scratch runs left
            return TILE + 7, R[12] - 4
        return resume, R[12] - (2 if pc == CLEAR else 0)      # PUSH AF
    sp = R[12]
    return get(sp) | get(sp + 1) << 8, sp + 2


def event(patch, pc, get, R, st):
    """The original's and the patched code from this state to the site's end. -> (failures, the original's overlay,
    the patched run's overlay, hook T at 3.5 MHz minus the original's)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop, stop_sp = _stop(pc, get, R)
    fl = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'swb-o')
    po = _Ports()
    so.set_tracer(po)
    if not _run(so, stop, stop_sp):
        fl.append('original did not reach the end of the site')
    p = _OvP(get, patch, patch.psite, st)
    sp = machine(Sim, p, list(R), 'swb-p')
    install(sp, st.nextreg)
    sp.set_tracer(_Ports(st))
    n0 = len(st.ports)
    speed = st.nr.get(7, 0)
    st.flags.clear()
    try:
        reached = _run(sp, stop, stop_sp, st=st)
    except Exception as x:                     # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]], o, p, 0
    if not reached:
        return fl + ['hook did not reach the end of the site'], o, p, 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %04X, patched %04X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if st.nr.get(7, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, st.nr.get(7, 0)))
    if st.nr.get(0x50, 255) != 255 or st.nr.get(0x51, 255) != 255:
        fl.append('MMU not restored')
    if po.ports != st.ports[n0:]:
        fl.append('port writes differ %s %s' % (po.ports[:3], st.ports[n0:][:3]))
    del st.ports[n0:]
    fl += [k for k in st.flags]
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        if top - DEAD <= a < top:
            continue
        vo, vp = o.ov.get(a, get(a)), p.ov.get(a, get(a))
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    st.t_orig = so.registers[25] - R[25]
    return fl, o, p, st.real - st.t_orig


# ---- the truth, read from the original's own code ------------------------------------------------------------------
def opaque(pc, get, R):
    """{row: pixels} the column at the site makes opaque in its work page (D): the original's own CALL run twice on
    a copy whose page D is a scratch page filled 0, then 7 (a pixel set in the 0 run or cleared in the 7 run)."""
    from .simpool import machine
    Sim = _rw()
    runs = []
    for fill in (0, 7):
        o = _Ov(get)
        for a in range(SCR, SCR + 256):
            o[a] = fill
        r = list(R)
        r[4] = 0x40                             # D: the scratch page (the screen's first page, in the copy only)
        s = machine(Sim, o, r, 'swb-t')
        s.set_tracer(_Ports())
        stop, sp = (TILE + 7, R[12] - 4) if pc == TILE else (pc + 3, R[12])
        if not _run(s, stop, sp):
            raise AssertionError('the column at %04X did not return' % pc)
        runs.append([o[SCR + i] for i in range(256)])
    return {i: (z | ~k) & 7 for i, (z, k) in enumerate(zip(*runs)) if (z | ~k) & 7}


def screen_xy(a):
    return (a & 31) * 8, (a >> 8 & 7) | (a >> 2 & 0x38) | (a >> 5 & 0xC0)


class Truth:
    """The owner of every work-area byte ({(page, row): (pixels, colour)}) and the figure layer the screen should
    show ({(x, y): colour})."""
    def __init__(self):
        self.own = {}
        self.layer = {}

    def column(self, pc, get, R):
        page = R[4]
        if pc == TILE:
            colour = 0
        else:
            rec = get(R[12] + REC[pc])
            colour = COLOURS.get(get(rec * 256 + TYPE_AT), 0)
        for row, px in opaque(pc, get, R).items():
            k = (page, row)
            bits, c = self.own.get(k, (0, 0))
            if colour:
                bits, c = bits | px, colour
            else:
                bits &= ~px
            if bits:
                self.own[k] = (bits, c)
            else:
                self.own.pop(k, None)

    def blit(self, get, y0):
        """After the original's blit (get: memory after it): the region's figure pixels."""
        w, h, sx = get(WIDTH_AT), get(ROWS_AT), get(SCROLL_X)
        out = []
        for p in range(w):
            for r in range(h):
                page, row, y = FIRST_PAGE + p, FIRST_ROW + r, y0 + r
                bits, c = self.own.get((page, row), (0, 0))
                bits &= get(page * 256 + row)
                for b in range(3):
                    x = (8 + 3 * (sx + p) + 2 - b) & 255
                    if y >= 192:
                        continue
                    if bits >> b & 1:
                        self.layer[(x, y)] = c
                        out.append((x, y))
                    else:
                        self.layer.pop((x, y), None)
        return out

    def fog(self, get, hl):
        for r in range(8):
            for k in range(2):
                a = ((hl >> 8) + r) << 8 | ((hl + k) & 255)
                x, y = screen_xy(a)
                v = get(a)
                for b in range(8):
                    if not v & 0x80 >> b:
                        self.layer.pop((x + b, y), None)

    def plane(self):
        """The owner plane as the hook keeps it (asm own_at): 16 pages of 64 rows."""
        out = bytearray(1024)
        for (page, row), (bits, c) in self.own.items():
            p, r = page - FIRST_PAGE, row - FIRST_ROW
            if 0 <= p < 16 and 0 <= r < 64:
                out[p * 64 + r] = c << 3 | bits
        return bytes(out)


def _ink(get, x, y):
    a = SCR | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3
    return get(a) >> (7 - (x & 7)) & 1


def _prep(patch):
    from .build import rom48
    patch.rom0 = bytes(rom48())
    patch.psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    return patch


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the recording. At every site: the patched code against the original's (registers but R, all RAM but
    dead stack, clock, MMU, ports, ROM writes). At every column: the hook's owner plane against the truth. After every
    blit, fog and clear: the sprite layer against the truth's figure layer; each figure pixel also ink on the
    original's screen (the blit's mapping). -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    _prep(patch)
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    cnt = collections.Counter()
    win = collections.Counter()
    SITE = {a for a, old, new in patch.sites}

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.reset()

        def reset(h):
            h.st = State(patch)
            h.truth = Truth()

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            h.reset()
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress and n % 500 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 4:
                ex[k].append((h.frame,) + tuple(info))

        def get(h, a):
            m = h.mem
            return m.m[a] if hasattr(m, 'm') else m[a]

        def before(h, pc):
            if pc in SEQUELS or pc in INTERIORS:
                cnt[pc] += 1
                return
            if pc not in SITES:
                return
            cnt[pc] += 1
            kind = SITES[pc][4]
            c[kind] += 1
            R = list(h.R)
            if collect and sum(1 for x in states if x[0] == pc) < collect and c[kind] % 7 == 1:
                states.append((pc, R, bytes(h.get(a) for a in range(65536)), bytes(h.st.code)))
            if pc in (COL_N, COL_M, TILE):
                h.truth.column(pc, h.get, R)
            if pc not in SITE:
                return
            fl, o, p, t = event(patch, pc, h.get, R, h.st)
            c['real T the hooks add (3.5 MHz), ' + kind] += t
            win[h.frame // WINDOW] += t
            c['original T, ' + kind] += getattr(h.st, 't_orig', 0)
            for k in fl:
                h.fail('%s: %s' % (kind, k.split(':')[0] if k.startswith(('memory', 'register')) else k), (k,))
            if pc in (COL_N, COL_M, TILE):
                got = bytes(h.st.code[PLANE:PLANE + 1024])
                if got != h.truth.plane():
                    want = h.truth.plane()
                    bad = [i for i in range(1024) if got[i] != want[i]]
                    h.fail('owner plane differs', (kind, len(bad), [(hex(FIRST_PAGE + i // 64), hex(FIRST_ROW + i % 64),
                                                                     want[i], got[i]) for i in bad[:3]]))
                    h.st.code[PLANE:PLANE + 1024] = want
                c['owner bytes compared'] += 1024
                return
            if pc == BLIT:
                d = R[4]
                y0 = (d & 7) | (R[5] >> 2 & 0x38) | (d << 3 & 0xC0)
                px = h.truth.blit(o.__getitem__, y0)
                off = [q for q in px if not _ink(o.__getitem__, *q)]
                if off:
                    h.fail('figure pixel not ink on the screen (mapping)', (len(off), off[:3]))
                c['figure pixels blitted'] += len(px)
            elif pc == FOG:
                h.truth.fog(o.__getitem__, R[6] << 8 | R[7])
            elif pc == CLEAR:
                h.truth.layer = {}
            problems = []
            layer = h.st.layer(problems)
            if layer != h.truth.layer or problems:
                dd = set(layer.items()) ^ set(h.truth.layer.items())
                h.fail('sprite layer differs after the ' + kind, (len(dd), sorted(dd)[:3], problems[:2]))
                h.resync()
            c['sprite pixels compared'] += len(layer)
            c['layer checks'] += 1
            c['most sprites on show'] = max(c['most sprites on show'], sum(1 for a in h.st.attr if a[3] & 0x80))

        def resync(h):
            """After a reported difference: on from the truth, so one fault is not counted at every later check."""
            st = State(patch)
            st.nr = h.st.nr
            st.code[PLANE:PLANE + 1024] = h.truth.plane()
            plane = h.truth.plane()
            st.code[PCOUNT:PCOUNT + 16] = bytes(sum(1 for b in plane[p * 64:p * 64 + 64] if b) for p in range(16))
            h.st = st
            h.truth.layer = {}

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    if win:
        ex['pace: real time the hooks add, % of a 500-frame window (model at 6.5 x for 28 MHz)'] = [
            {'whole recording': round(100.0 * sum(win.values()) / (FRAME_T * max(1, c['frames'])), 2),
             'worst window': round(100.0 * max(win.values()) / (FRAME_T * WINDOW), 2),
             'best window': round(100.0 * min(win.values()) / (FRAME_T * WINDOW), 2)}]
    for a, site in INTERIORS.items():
        if cnt[a]:
            c['jump into a patched instruction (%04X)!' % a] += 1
    for a, site in SEQUELS.items():
        if cnt[a] != cnt[site]:
            c['jump into a displaced instruction (%04X)!' % a] += 1
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- cases the recording may not reach, the broken builds ------------------------------------------------------------
def _site_run(patch, pc, R, mem, code, speed, shown=False):
    st = State(patch)
    st.code[:] = code
    for a, b in ((0, 0xE00), (patch.syms['ven'] - 0x2000, patch.syms['ven_end'] - 0x2000)):
        st.code[a:b] = patch.ram[a:b]           # the hook code is the patch's own (a negative control's), data the state's
    st.nr[7] = speed
    if shown:
        for k in range(128):
            st.attr[k] = [40, 40, 0, 0xC0 | k >> 1, 0x80 | (k & 1) << 6]
    R2 = list(R)
    R2[24] = pc
    fl, o, p, t = event(patch, pc, mem.__getitem__, R2, st)
    return fl, st


def unit_tests(patch, states, neg=True):
    """Every site entered at each CPU speed from captured states (exit speed, same result); the clear hook from every
    state with all sprites shown (hooklib.hide_cases)."""
    _prep(patch)
    c = collections.Counter()
    by = collections.defaultdict(list)
    for pc, R, mem, code in states:
        by[pc].append((R, mem, code))
    for pc, lst in by.items():
        R, mem, code = lst[0]

        def run(site, clock):
            fl, st = _site_run(patch, site, R, mem, code, clock)
            for k in fl:
                c['%s at clock %d: %s FAIL!' % (SITES[site][4], clock, k[:60])] += 1
            return st.nr.get(7, 0), (bytes(st.code[0x1000:0x1400]), sorted(st.layer().items()))
        k, rows = hooklib.every_site([pc], run)
        c.update(k)
    hide = hooklib.hide_cases([x for x in states if x[0] == CLEAR] or [], {CLEAR: 'clear'},
                              lambda pc, s, speed: (lambda r: (r[0], {i for i, a in enumerate(r[1].attr) if a[3] & 0x80}))(
                                  _site_run(patch, pc, s[1], s[2], s[3], speed, shown=True)))
    c.update(hide)
    if not any(x[0] == CLEAR for x in states) and states:
        pc, R, mem, code = states[0]                 # no clear captured: from another state, the clear's entry
        for speed in range(4):
            fl, st = _site_run(patch, CLEAR, R, mem, code, speed, shown=True)
            bad = fl + ['sprite left shown' for a in st.attr if a[3] & 0x80][:1]
            c['clear hook %s' % ('FAIL!' if bad else 'ok')] += 1
    return c


def _broken(patch, sym, new):
    q = copy.copy(patch)
    a = patch.syms[sym] - 0x2000
    ram = bytearray(patch.ram)
    ram[a:a + len(new)] = new
    q.ram = ram
    return q


def negative_patches(patch):
    no_site = copy.copy(patch)
    no_site.sites = [s for s in patch.sites if s[0] != COL_N]
    return [('entity column owns nothing', _broken(patch, 'neg_col', b'\0\0\0')),
            ('tile column takes nothing back', _broken(patch, 'neg_tile', b'\0\0\0')),
            ('figures one pixel right', _broken(patch, 'neg_x', b'\xC6\x09')),
            ('blit hook leaves the CPU at 28 MHz', _broken(patch, 'neg_spd', bytes(8))),
            ('clear leaves the sprites', _broken(patch, 'neg_clr', b'\xc9')),
            ('entity column site not applied', no_site)]


def auto(a, z80, name, out, say):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : switchblade (owner plane beside the work area, figures as sprites over the ULA)')
    plain = os.path.join(str(out), name + '.nex')
    conv = zt.convert(str(z80), plain, None, True, quiet=True, keep_printer_buffer=True)   # the stack at 0x5BFE
    bad = check(plain, str(z80), None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch(z80)
    spr = os.path.join(str(out), name + '_sprites.nex')
    conv = zt.convert(str(z80), spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, str(z80), patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    ok = not bad and not bad2
    say('Colours   : %s' % ', '.join('type %02X %s' % (t, COLOUR_NAMES[v]) for t, v in sorted(COLOURS.items())))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['layer checks'] or not c['figure pixels blitted']:
            fails['no figure blitted: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!') or k.endswith('!')})
        negs = negative_patches(patch)
        missed = []
        for nm, q in negs:                      # every control runs the replay, then the unit cases on its own code
            nc = verify(q, r, stop=min(quick or 1600, 1600))[0]
            if not any(k.endswith('!') for k in nc) and not any(k.endswith('!') for k in unit_tests(q, states[:4])):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negs})
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %d cases%s; negative controls: %d of %d caught' % (
            sum(v for k, v in u.items() if not k.startswith('  ')), '' if not any(k.endswith('!') for k in u) else ' (failures)',
            len(negs) - len(missed), len(negs)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d entity columns, %d tile columns, %d blits, %d fogs, %d clears, '
            '%d layer checks, %d sprite pixels, %d figure pixels blitted, most sprites %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['entity column'], c['tile column'], c['blit'],
                c['fog'], c['clear'], c['layer checks'], c['sprite pixels compared'], c['figure pixels blitted'],
                c['most sprites on show'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
