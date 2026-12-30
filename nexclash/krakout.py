"""Krakout (Gremlin Graphics, 1987, 48K) - engine 'krakout': the moving figures as hardware sprites over the game's own
screen. Facts and decisions: games/krakout.md; hooks: asm/krakout_hooks.asm.

The game keeps a table of figure records (bat, ball, aliens, effects: x, y, a pointer to a 16 x 16 image). Each frame it
ORs every active figure into a back buffer, copies the changed cells to the screen and restores them from the tile
graphics. Nothing the game does changes: the ULA keeps its own figure pixels. Three hooks put a sprite exactly over
each figure (the same pixels, so the opaque sprite hides them): the composer's entry notes the figure, the frame
routine's CALL of the restore (right after the copier) writes the sprites, the screen clear hides them. The verify
reads the truth from the records and the game's image bytes, and each figure pixel must also be ink on the original's
screen.
"""
import collections
import copy
import os
import zlib

from . import enginekit, hooklib, hwaddr, runchecks, sitetable
from .detectors import is_krakout      # noqa: F401  (the registry's detector)

T = sitetable.load('krakout')
S = T.site
CODE_PAGE, ROM_PAGE, PAT_PAGE = 24, 25, 26
FIG, GFX, CLEAR = S('plotter.entry'), S('gfx.table'), S('screen.clear')
COM = S('local.frame.routine') + 6                  # the frame routine's third CALL: the restore
NIMG = 96                                           # images in the pattern memory (the graphics table's first 96)
START_GFX, GFX_SIZE = S('local.gfx.start'), 0xB20    # where the pictures lie until the game's first lines move them
KNOWN, KNOWN_CRC = (7, 41), 0x0B1A7989                  # not-address: pictures every release has the same, and their check value
NFIG = 16
NSKIP = 6                                           # images 0-5 lie in the system variables: the ULA keeps them
SITES = {   # addr: (original, opcode, hook symbol, resume, kind, bytes the stop leaves on the stack)
    FIG: ('cd11bb', 0xCD, 'h_fig', FIG + 3, 'composer', 0),
    COM: ('cd38bb', 0xCD, 'h_com', COM + 3, 'commit', 0),
    CLEAR: ('210040', 0xC3, 'h_clr', CLEAR + 3, 'clear', 0),
}
INTERIORS = {a + k: a for a in SITES for k in (1, 2)}
SEQUELS = {CLEAR + 3: CLEAR}
# every register but I (13), R is kept too: the game takes random numbers from R. 12 is SP, 25 T
CMP = list(range(0, 13)) + [14, 15] + list(range(16, 25)) + [26, 27]
# design line 4: one colour a figure type, by the image's number in the graphics table. Index into the setup's palette.
COLOURS = [(8, 13, 1), (7, 8, 2), (19, 24, 3)]     # image numbers (a 32-byte step from the table's start): bat, ball, effects
COLOUR_REST = 4                                                                  # every other figure (aliens)
COLOUR_NAMES = {1: 'bright cyan (the bat)', 2: 'bright white (the ball)', 3: 'bright yellow (effects)',
                4: 'bright green (aliens and everything else)'}
PALETTE = {1: 0x1F, 2: 0xFF, 3: 0xFC, 4: 0x1C}      # RRRGGGBB
PAT_SIZE = 16384                 # not-address: the Next's sprite pattern memory
RAM = hwaddr.BANK_SIZE           # the game's RAM starts after the ROM
SCR = hwaddr.SCREEN
FAST = 6.5                       # 28 MHz's real factor with the read wait states (hooklib.NextModel)
FRAME_T = 69888                  # not-address: T a 48K frame
WINDOW = 500                     # frames a pace window
DEAD = 64                        # stack bytes below SP a hook may leave different (its own calls and pushes)


def colour_of(g):
    for lo, hi, c in COLOURS:
        if lo <= (g - GFX) // 32 < hi:
            return c
    return COLOUR_REST


def load_profile():
    return enginekit.load_profile('krakout')


def moved_in(mem):
    """The memory with the pictures at the table. The game's first lines move them there from START_GFX, and the released .z80 is
    a state before that. ValueError: they are at neither place."""
    here = lambda g: zlib.crc32(bytes(mem[g + 32 * KNOWN[0]:g + 32 * KNOWN[1]])) == KNOWN_CRC
    if here(GFX):
        return mem
    if not here(START_GFX):
        raise ValueError('the figure graphics are neither at %04X nor at %04X' % (GFX, START_GFX))
    out = bytearray(mem[0:4 * RAM])
    out[GFX:GFX + GFX_SIZE] = mem[START_GFX:START_GFX + GFX_SIZE]
    return out


def patterns(mem):
    """The first NIMG images of the graphics table as 4-bit sprite patterns (128 bytes each; a nibble is the figure's
    colour or 0). Row j of an image: the left byte at g + 2j + 1, the right at g + 2j."""
    out = bytearray()
    for n in range(NIMG):
        g = GFX + 32 * n
        c = colour_of(g)
        for j in range(16):
            w = mem[g + 2 * j + 1] << 8 | mem[g + 2 * j]
            for k in range(0, 16, 2):
                out.append((c if w >> (15 - k) & 1 else 0) << 4 | (c if w >> (14 - k) & 1 else 0))
    return bytes(out)


def _memory(source):
    from skoolkit.snapshot import Snapshot
    return Snapshot.get(str(source)).memory


class Patch:
    name = 'Krakout: the figures as hardware sprites'
    uses_printer_buffer = False
    tail_addr = hwaddr.PRINTER_BUFFER   # the start-up tail: the printer buffer, never read before written in the recording
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, source=None):
        from .build import rom48
        self.source = str(source) if source else None
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.ven = bytes.fromhex(h['ven'])
        pal = self.syms['pal'] - self.setup_call
        setup = bytearray.fromhex(h['setup'])
        for i, v in PALETTE.items():
            setup[pal + i] = v
        self.stub_extra = bytes(setup)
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
        self.pat = patterns(moved_in(_memory(source))) if source else bytes(NIMG * 128)
        self.extra_banks = {CODE_PAGE // 2: bytes(self.ram) + bytes(self.page),
                            PAT_PAGE // 2: self.pat + bytes(2 * 8192 - len(self.pat))}
        self.sites = [(a, bytes.fromhex(s[0]), bytes((s[1],)) + self.syms[s[2]].to_bytes(2, 'little'))
                      for a, s in SITES.items()]

    def apply(self, snap):
        if not is_krakout(snap):
            raise ValueError('Not the supported Krakout snapshot')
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
    """What persists between hooks: the code page, the Next's registers, sprite attributes and patterns."""
    def __init__(self, patch):
        self.code = bytearray(patch.ram)
        self.nr = {7: 0, 0x50: 255, 0x51: 255, 0x15: 1}
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(PAT_SIZE)
        self.pat[:len(patch.pat)] = patch.pat
        self.slot = 0
        self.bi = 0
        self.sel = 0
        self.ports = []
        self.flags = collections.Counter()

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if reg == 0x34:
            self.slot, self.bi = val & 0x7F, 0
        elif 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def sprite_byte(self, val):
        a = self.attr[self.slot]
        a[self.bi] = val
        self.bi += 1
        if self.bi == 5 or (self.bi == 4 and not a[3] & 0x40):
            self.slot, self.bi = (self.slot + 1) & 0x7F, 0

    def port(self, port, val):
        if port & 0xFF == 0x57:
            self.sprite_byte(val)
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.slot, self.bi = val & 0x7F, 0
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
    """The patched machine: the alt ROM (or the code page at slot 1, as NR 0x51 maps it), the site bytes patched."""
    def __init__(self, get, patch, psite, st):
        _Ov.__init__(self, get)
        self.patch, self.psite, self.st, self.romw = patch, psite, st, 0
        self.rom = patch.rom0

    def __getitem__(self, a):
        if a < RAM:
            if a >= 0x2000:
                return self.st.code[a - 0x2000] if self.st.nr.get(0x51, 255) == CODE_PAGE else self.patch.page[a - 0x2000]
            return self.rom[a]
        v = self.psite.get(a)
        return _Ov.__getitem__(self, a) if v is None else v

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
            return
        if a >= 0x2000 and self.st.nr.get(0x51, 255) == CODE_PAGE:
            self.st.code[a - 0x2000] = v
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


def _stop(pc, R):
    """Where the original's instructions at the site end: (pc, sp)."""
    return SITES[pc][3], R[12] - SITES[pc][5]


def event(patch, pc, get, R, st):
    """The original's and the patched code from this state to the site's end. -> (failures, the original's overlay,
    the patched run's overlay, hook T at 3.5 MHz minus the original's)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop, stop_sp = _stop(pc, R)
    fl = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'krk-o')
    po = _Ports()
    so.set_tracer(po)
    if not _run(so, stop, stop_sp):
        fl.append('original did not reach the end of the site')
    p = _OvP(get, patch, patch.psite, st)
    sp = machine(Sim, p, list(R), 'krk-p')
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


# ---- the truth, read from the records and the game's image bytes -----------------------------------------------------
class Truth:
    """The figures the composer was called for this frame: {(x, y): {colours}} the sprite layer should show."""
    def __init__(self):
        self.figs = []

    def note(self, get, R):
        ix = R[8] << 8 | R[9]
        g = get(ix + 6) | get(ix + 7) << 8
        if (g - GFX) // 32 >= NSKIP:
            self.figs.append((get(ix), get(ix + 1), g))

    def layer(self, get):
        out = collections.defaultdict(set)
        for x, y, g in self.figs:
            c = colour_of(g)
            for j in range(16):
                w = get(g + 2 * j + 1) << 8 | get(g + 2 * j)
                for k in range(16):
                    if w >> (15 - k) & 1 and x + k < 256 and y + j < 192:
                        out[(x + k, y + j)].add(c)
        return out


def _ink(get, x, y):
    a = SCR | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3
    return get(a) >> (7 - (x & 7)) & 1


def _prep(patch):
    from .build import rom48
    patch.rom0 = bytes(rom48())
    patch.psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    return patch


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the recording. At every site: the patched code against the original's (registers incl. R, all RAM but
    dead stack, clock, MMU, ports, ROM writes). At every commit: the sprite layer against the truth (the figures the
    composer was called for), each figure pixel also ink on the original's screen; after every clear: no sprite.
    -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    _prep(patch)
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    cnt = collections.Counter()
    win = collections.Counter()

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
            if pc == FIG:
                h.truth.note(h.get, R)
            fl, o, p, t = event(patch, pc, h.get, R, h.st)
            c['real T the hooks add (3.5 MHz), ' + kind] += t
            win[h.frame // WINDOW] += t
            c['original T, ' + kind] += getattr(h.st, 't_orig', 0)
            for k in fl:
                h.fail('%s: %s' % (kind, k.split(':')[0] if k.startswith(('memory', 'register')) else k), (k,))
            if pc == FIG:
                if len(h.truth.figs) > NFIG:
                    h.fail('more figures than the table holds', (len(h.truth.figs),))
                return
            if pc == CLEAR:
                h.truth.figs = []
            want = h.truth.layer(h.get)
            if pc == COM:
                off = [q for q in want if not _ink(h.get, *q)]
                if off:
                    h.fail('figure pixel not ink on the screen (mapping)', (len(off), off[:3]))
                c['figure pixels'] += len(want)
            problems = []
            layer = h.st.layer(problems)
            bad = {q for q in set(layer) | set(want) if layer.get(q) not in want.get(q, ())}
            if bad or problems:
                h.fail('sprite layer differs after the ' + kind, (len(bad), [(q, layer.get(q), sorted(want.get(q, ()))) for q in sorted(bad)[:3]], problems[:2], h.truth.figs))
                h.resync()
            c['sprite pixels compared'] += len(layer)
            c['layer checks'] += 1
            c['most sprites on show'] = max(c['most sprites on show'], sum(1 for a in h.st.attr if a[3] & 0x80))
            if pc == COM:
                h.truth.figs = []
            c['hook counts bad/overflow'] += h.st.code[patch.syms['v_bad'] - 0x2000] + h.st.code[patch.syms['v_ovf'] - 0x2000]

        def resync(h):
            """After a reported difference: on from the truth, so one fault is not counted at every later check."""
            st = State(patch)
            st.nr = h.st.nr
            h.st = st
            h.truth.figs = []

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
    if c['hook counts bad/overflow']:
        c['figure not in the table or past it!'] += 1
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- cases the recording may not reach, the broken builds ------------------------------------------------------------
def _site_run(patch, pc, R, mem, code, speed, shown=False):
    st = State(patch)
    st.code[:] = code
    for a, b in ((0, 0xE00), (patch.syms['ven'] - 0x2000, patch.syms['ven_end'] - 0x2000)):
        st.code[a:b] = patch.ram[a:b]           # the hook code is the patch's own (a negative control's), data the state's
    st.nr[7] = speed
    if shown:
        for k in range(NFIG):                   # every sprite the table can show, as the last commit left them
            st.attr[k] = [40, 40, 0, 0xC0 | k >> 1, 0x80 | (k & 1) << 6]
        st.code[patch.syms['v_prev'] - 0x2000] = NFIG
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
            st.code[patch.syms['v_spd'] - 0x2000] = 0         # the caller's speed, kept by the hooks: differs by design
            return st.nr.get(7, 0), (bytes(st.code[0x1600:0x1700]), sorted(st.layer().items()))
        k, rows = hooklib.every_site([pc], run)
        c.update(k)
    if states:
        pc0, R, mem, code = states[0]           # the clear from any state: its entry hides every sprite, at every speed
        for speed in range(4):
            fl, st = _site_run(patch, CLEAR, R, mem, code, speed, shown=True)
            bad = fl + ['sprite left shown' for a in st.attr if a[3] & 0x80][:1]
            c['clear hook %s' % ('FAIL!' if bad else 'ok')] += 1
    return c


def _broken(patch, sym, new, skip=0):
    q = copy.copy(patch)
    a = patch.syms[sym] - 0x2000 + skip
    ram = bytearray(patch.ram)
    ram[a:a + len(new)] = new
    q.ram = ram
    return q


def negative_patches(patch):
    no_site = copy.copy(patch)
    no_site.sites = [s for s in patch.sites if s[0] != FIG]
    return [('figure never noted', _broken(patch, 'fig', b'\xc9')),
            ('sprites never committed', _broken(patch, 'com', b'\xc9')),
            ('sprites one pixel right', _broken(patch, 'fig.neg_x', b'\xC6\x21')),
            ('image number wrong', _broken(patch, 'fig.neg_img', b'\x00\x00')),
            ('hook leaves the CPU at 28 MHz', _broken(patch, 'fig.neg_spd', bytes(3))),
            ('clear leaves the sprites', _broken(patch, 'clr', b'\xc9')),
            ('composer site not applied', no_site)]


def auto(a, z80, name, out, say):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : krakout (the game\'s figure records, sprites over the ULA)')
    plain = os.path.join(str(out), name + '.nex')
    conv = zt.convert(str(z80), plain, hwaddr.PRINTER_BUFFER, True, quiet=True)
    bad = check(plain, str(z80), None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch(z80)
    spr = os.path.join(str(out), name + '_sprites.nex')
    conv = zt.convert(str(z80), spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, str(z80), patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    ok = not bad and not bad2
    say('Colours   : %s' % ', '.join(COLOUR_NAMES[v] for v in sorted(COLOUR_NAMES)))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['layer checks'] or not c['figure pixels']:
            fails['no figure committed: nothing verified'] = 1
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
        say('Verify    : %s  %d frames, %d segments, %d composer calls, %d commits, %d clears, %d layer checks, '
            '%d sprite pixels, %d figure pixels, most sprites %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['composer'], c['commit'], c['clear'],
                c['layer checks'], c['sprite pixels compared'], c['figure pixels'], c['most sprites on show'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
