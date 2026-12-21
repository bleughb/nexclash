"""Way of the Tiger (Kixx, 48K) - engine 'way_of_the_tiger_1986_kixx': the two fighters as hardware sprites over the game's
scenery. Facts and decisions: games/way_of_the_tiger_1986_kixx.md; hooks: asm/way_of_the_tiger_1986_kixx_hooks.asm;
places: docs/sites/way_of_the_tiger_1986_kixx.json (registered by that table).

The game composes the play area in a back buffer in screen layout (SITE buffer.base), draws scenery objects and fighters
through ONE part plotter (local.figure.part), then local.copier.band copies buffer rows y 32-127 to the screen. The hook
at the plotter runs a copy of its body twice for a fighter's part, once on plane 0 (0x00) and once on plane 1 (0xFF), each
a Next page at MMU slot 1; the original's buffer is (buffer AND plane 1) OR plane 0. The copier hook shows plane 0 as
16 x 16 sprites, takes the fighters' paper out of the buffer and clears the planes; the window hook hides the sprites.

verify() replays the recording on the original and runs the hooks from the same state at every part plot, every copier
call and every window: registers, memory, the buffer algebra (fresh planes per plot), and at the copier the screen the
player gets (the ULA plus the sprites) against the original's screen.
"""
import collections
import copy
import os

from . import hwaddr, runchecks, sitetable, visiblecheck
from .hooklib import CMP
from .detectors import is_way_of_the_tiger_1986_kixx      # noqa: F401  (the registry's detector)

NAME = 'way_of_the_tiger_1986_kixx'
T = sitetable.load(NAME)
S = T.site
PART, PLAYER, COPY, WINDOW = S('local.figure.part'), S('local.figure.player'), S('local.copier.band'), S('local.window.draw')
SCEN_RET = S('local.objects.part_call') + 3
V_FIGS = 0x3833             # not-address: the hooks' flag (asm V_FIGS)
SCRATCH = (S('local.figure.sp_save'), S('local.figure.sp_save') + 1)   # the SP the column routine keeps for itself
BASE = S('buffer.base')
PAGE_A, PAGE_B = 24, 25     # not-address: Next pages at MMU slot 1 (asm PAGE_A / PAGE_B): bank 12
PLANE, PSIZE = 0x2000, 0x1000
CODE_ORG = 0x3000
RESTORE, REGBLOCK = 0x3A00, 0x3B00
FONT = 0x3D00               # the ROM character set: the game prints with it, so both pages carry it
TAIL_ADDR = hwaddr.PRINTER_BUFFER
PLAY_ROWS = (32, 128)       # not-address: buffer / screen rows the copier shows (y)
PLAY_COLS = (1, 31)         # not-address: bytes of a row it shows
DEAD = 64                   # not-address: stack bytes below SP a hook may leave different
TYPES = ('player', 'opponent')
COLOURS = ('blue (the player)', 'red (the opponent)')
SITES = ((PART, 'h_part', 'local.figure.part'), (PLAYER, 'h_player', 'local.figure.player'),
         (COPY, 'h_copy', 'local.copier.band'), (WINDOW, 'h_window', 'local.window.draw'))


def load_profile():
    from . import enginekit
    return enginekit.load_profile(NAME)


def restore_tail(p, s):
    """The start-up tail puts the snapshot's printer-buffer bytes back before the game starts (the game keeps variables
    at 0x5B00): the tail jumps to code in page A, which copies a backup over the tail and runs the register restore."""
    from . import z80tonex as zt
    tail, _, restore, _ = zt.build_tail(s, p.tail_addr, p.slot1, False)
    entry = RESTORE + len(tail)
    code = (b'\xF3\x21' + zt.w16(RESTORE) + b'\x11' + zt.w16(p.tail_addr) + b'\x01' + zt.w16(len(tail)) + b'\xED\xB0'
            + tail[restore:])
    end = entry + len(code)
    if end > REGBLOCK:
        raise ValueError('tail restore 0x%04X-0x%04X runs into the register block' % (RESTORE, end))
    page = bytearray(p.page)
    page[RESTORE - 0x2000:entry - 0x2000] = bytes(s.read(p.tail_addr + i) for i in range(len(tail)))
    page[entry - 0x2000:end - 0x2000] = code
    p.page = bytes(page)
    p.original_pc, p.tail_restore_bytes, s.pc = s.pc, len(tail), entry


class _PagePatch:
    stub_extra = b''
    setup_call = None
    hook_page_data = b''
    uses_printer_buffer = True
    keep_printer_buffer = True
    tail_addr = TAIL_ADDR

    def __init__(self, code=b''):
        from .nextboot import _roms
        font = bytes(_roms()[0][FONT:hwaddr.SCREEN])
        a = bytearray(8192)
        a[CODE_ORG - 0x2000:CODE_ORG - 0x2000 + len(code)] = code
        b = bytearray(b'\xFF' * PSIZE + bytes(8192 - PSIZE))
        b[CODE_ORG - 0x2000:CODE_ORG - 0x2000 + len(code)] = code
        if CODE_ORG + len(code) > RESTORE:
            raise ValueError('hook page block runs into the tail restore')
        a[FONT - 0x2000:] = font
        b[FONT - 0x2000:] = font
        self.page, self.page_b = bytes(a), bytes(b)
        self.slot1 = (PAGE_A, REGBLOCK)
        self.sites = []
        self.extra_banks = {PAGE_A // 2: self.page + self.page_b}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Way of the Tiger patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
        bs = hwaddr.BANK_SIZE
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:bs]), bytes(ram[bs:2 * bs]), bytes(ram[2 * bs:])
        restore_tail(self, snap)
        self.extra_banks = {PAGE_A // 2: self.page + self.page_b}


class PlainPatch(_PagePatch):
    """The plain .nex: no hooks; page A holds only the tail restore."""
    name = 'Way of the Tiger plain conversion'


class Patch(_PagePatch):
    name = 'Way of the Tiger fighters -> hardware sprites (two plane pages at MMU slot 1)'

    def __init__(self, prof=None, code=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        if self.syms['h_part'] != CODE_ORG:
            raise ValueError('hook code assembled at 0x%04X, not 0x%04X' % (self.syms['h_part'], CODE_ORG))
        self.code = code if code is not None else bytes.fromhex(h['page'])
        super().__init__(self.code)
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.sites = [(a, T.expected(n)[:3], b'\xC3' + self.syms[sym].to_bytes(2, 'little')) for a, sym, n in SITES]


def build(z80, out, name, say=print):
    """Both builds with their boot checks. -> (ok, patch)"""
    import hashlib
    from . import z80tonex as zt
    from .enginekit import restored_boot_check
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    bad, patch = [], None
    for label, p, suffix in (('Plain', PlainPatch(), ''), ('Sprites', Patch(), '_sprites')):
        path = os.path.join(out, name + suffix + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=p, keep_printer_buffer=True)
        b = check(path, z80, p, (conv[1], conv[1] + len(conv[2])))
        b += restored_boot_check(path, z80, p) + restored_boot_check(path, z80, p, nexload=True)
        say('%-10s: %s  %s  boot %s  (tail 0x%04X, %d bytes, put back)' % (
            label, os.path.basename(path), md5(path), 'OK' if not b else 'MISMATCH %s' % str(b[:3])[:200],
            conv[1], len(conv[2])))
        bad += b
        patch = p
    return not bad, patch


# ---------------------------------------------------------------------------------------------
# The Next as the hooks see it: MMU slot 1 between the two pages, sprites (hooklib.NextModel)
# ---------------------------------------------------------------------------------------------

def _patched_sim(patch, mem, regs, pages, ns, speed=0):
    """A simulator on mem (the game's 64K, sites patched here) with page A at slot 1; pages = [A, B] (bytearrays,
    updated in place when the hook maps the other one); ns = (pattern, attrs) carried between events."""
    from . import sk, simpool
    from .hooklib import NextModel
    m = bytearray(mem)
    for a, old, new in patch.sites:
        m[a:a + len(new)] = new
    m[0x2000:hwaddr.SCREEN] = pages[0]
    sim = simpool.machine(sk.rw_simulator(), m, list(regs), slot='wott_patched', copy=True)
    nm = NextModel(sim, speed=speed)
    nm.pattern[:] = ns[0]
    nm.attrs = [list(x) for x in ns[1]]
    cur = [0]
    base = nm.nextreg

    def nextreg(reg, v):
        if reg == 0x51 and v in (PAGE_A, PAGE_B):
            k = v - PAGE_A
            if k != cur[0]:
                pages[cur[0]][:] = sim.memory[0x2000:hwaddr.SCREEN]
                sim.memory[0x2000:hwaddr.SCREEN] = pages[k]
                cur[0] = k
            return
        base(reg, v)
    from . import z80n
    z80n.install(sim, nextreg)
    nm.nextreg = nextreg

    def done():
        pages[cur[0]][:] = sim.memory[0x2000:hwaddr.SCREEN]
        return cur[0]
    return sim, nm, done


def _run_to(sim, ret, sp, limit=3000000):
    R, m, ops = sim.registers, sim.memory, sim.opcodes
    n = 0
    while not (R[24] == ret and R[12] == sp):
        ops[m[R[24]]]()
        n += 1
        if n > limit:
            raise RuntimeError('no return to %04X after %d instructions (PC %04X)' % (ret, limit, R[24]))
    return n


def _orig_run(mem, regs, ret, sp):
    from skoolkit.simulator import Simulator
    from . import simpool
    sim = simpool.machine(Simulator, bytearray(mem), list(regs), slot='wott_orig', copy=True)
    _run_to(sim, ret, sp)
    return sim


def _rowaddr(y):
    return (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2


def _sprite_pixels(nm):
    """-> set of screen (x, y) the visible sprites cover with a non-transparent pixel (4-bit, index 0 transparent)."""
    out = set()
    for n, a in enumerate(nm.attrs):
        if not a[3] & 0x80:
            continue
        x = a[0] | (a[2] & 1) << 8
        y = a[1] | (a[4] & 1) << 8 if a[3] & 0x40 else a[1]
        if a[3] & 0x40 and a[4] & 0x80:
            pat = ((a[3] & 63) << 8) | (128 if a[4] & 0x40 else 0)
            for j in range(16):
                for i in range(16):
                    b = nm.pattern[pat + j * 8 + i // 2]
                    if (b >> 4 if i % 2 == 0 else b & 15):
                        out.add((x + i - 32, y + j - 32))
        else:
            for j in range(16):
                for i in range(16):
                    if nm.pattern[(a[3] & 63) * 256 + j * 16 + i] != 0xE3:
                        out.add((x + i - 32, y + j - 32))
    return out


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX on the original; an event at every part plot, copier call and window. -> (Counter, examples[, states])"""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    site_bytes = {a + i for a, _o, new in patch.sites for i in range(len(new))}

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.pages = [bytearray(patch.page), bytearray(patch.page_b)]
            h.ns = (bytearray(hwaddr.BANK_SIZE), [[0] * 5 for _ in range(128)])
            h.pb = None                 # the buffer as the patched game has it
            h.infig = None              # (ret, sp) while the original runs a figure part
            h.via_player = False
            h.fc = collections.Counter()    # hook calls in this frame, by kind
            h.ft = 0                        # T the hooks took in this frame

        def tick(h, kind, t, t0=0):
            """Pace: T of one patched hook run (Z80 T, counted at 3.5 MHz; the hooks run at 28 MHz)."""
            c['calls ' + kind] += 1
            c['T ' + kind] += t
            c['T original ' + kind] += t0
            c['Tmax ' + kind] = max(c['Tmax ' + kind], t)
            h.fc[kind] += 1
            h.ft += t

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            for k, v in h.fc.items():
                c['frame max calls ' + k] = max(c['frame max calls ' + k], v)
            c['frame max T'] = max(c['frame max T'], h.ft)
            c['frames with hook calls'] += bool(h.fc)
            h.fc.clear()
            h.ft = 0
            if progress and n % 500 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def snap(h):
            m = h.mem
            try:
                return bytearray(m[0:65536])
            except (TypeError, ValueError):
                return bytearray(m[a] for a in range(65536))

        def on_write(h, a, v, pc, mem):
            if a in site_bytes:
                h.fail('game wrote a patch site', (a,))
            elif BASE <= a < BASE + PSIZE and h.infig is None and h.pb is not None:
                h.pb[a - BASE] = v

        def before(h, pc):
            R = h.R
            if h.infig is not None and pc == h.infig[0] and R[12] == h.infig[1]:
                h.infig = None
            if pc == PLAYER:
                h.via_player = True
                h.part(pc, 1)
            elif pc == PART:
                if h.via_player:
                    h.via_player = False
                    return
                h.part(pc, 0)
            elif pc == COPY:
                h.copy()
            elif pc == WINDOW:
                h.window()

        def part(h, pc, player):
            R = list(h.R)
            mem = h.snap()
            if h.pb is None:
                h.pb = bytearray(mem[BASE:BASE + PSIZE])
            sp = R[12]
            ret = mem[sp] | mem[sp + 1] << 8
            kind = 'player' if player else ('scenery' if ret == SCEN_RET else 'opponent')
            c['plot ' + kind] += 1
            o = _orig_run(mem, R, ret, sp + 2)
            om = bytearray(o.memory[0:65536])
            oR = list(o.registers)
            # the patched run with fresh planes; the model pages take the result by the algebra
            pages = [bytearray(h.pages[0]), bytearray(h.pages[1])]
            pages[0][:PSIZE] = bytes(PSIZE)
            pages[1][:PSIZE] = b'\xFF' * PSIZE
            pm_in = bytearray(mem)
            pm_in[BASE:BASE + PSIZE] = mem[BASE:BASE + PSIZE]
            sim, nm, done = _patched_sim(patch, pm_in, R, pages, h.ns)
            try:
                _run_to(sim, ret, sp + 2)
            except Exception as e:      # noqa: BLE001 - a hook that runs away is a failure, not a crash
                h.fail('%s plot: patched code did not return' % kind, (str(e)[:80],))
                return
            if done() != 0:
                h.fail('%s plot: page B left at slot 1' % kind)
            pmem, pR = sim.memory, sim.registers
            h.tick('part', pR[25] - R[25], oR[25] - R[25])
            for i in CMP:
                if oR[i] != pR[i]:
                    h.fail('%s plot: register %d differs' % (kind, i), (oR[i], pR[i]))
                    break
            lo = sp - DEAD
            bad = [a for a in range(hwaddr.SCREEN, 0x10000)
                   if om[a] != pmem[a] and not (lo <= a < sp) and not (BASE <= a < BASE + PSIZE)
                   and a not in site_bytes and a not in SCRATCH]
            if bad:
                h.fail('%s plot: memory differs' % kind, (['%04X' % a for a in bad[:4]], len(bad)))
            p0, p1 = pages[0][:PSIZE], pages[1][:PSIZE]
            if kind == 'scenery':
                if any(om[BASE + i] != pmem[BASE + i] for i in range(PSIZE)):
                    h.fail('scenery plot: buffer differs')
                if not h.pages[0][V_FIGS - 0x2000]:
                    if any(p0) or any(b != 0xFF for b in p1):
                        h.fail('scenery plot: wrote a plane with no fighter drawn')
                    return
                c['scenery plots over fighters'] += 1
            else:
                h.infig = (ret, sp + 2)
            c['plot checks'] += kind != 'scenery'
            badb = [i for i in range(PSIZE) if om[BASE + i] != ((mem[BASE + i] & p1[i]) | p0[i])]
            if badb:
                h.fail('%s plot: buffer algebra fails' % kind, (['%04X' % (BASE + i) for i in badb[:4]], len(badb)))
            if kind != 'scenery' and any(pmem[BASE + i] != mem[BASE + i] for i in range(PSIZE)):
                h.fail('%s plot: the patched plot wrote the buffer' % kind)
            ink = sum(bin(b).count('1') for b in p0)
            c['plot ink pixels'] += ink
            outside = [i for i in range(PSIZE) if p0[i] and not _in_play(i)]
            if outside:
                c['plot ink outside the play area'] += len(outside)
            a, b = h.pages
            for i in range(PSIZE):
                a[i] = (a[i] & p1[i]) | p0[i]
                b[i] = (b[i] & p1[i]) | p0[i]
            a[PSIZE:] = pages[0][PSIZE:]
            if collect and len(states) < collect and c['plot checks'] % 25 == 1:
                states.append(('plot', R, bytes(mem)))

        def copy(h):
            R = list(h.R)
            mem = h.snap()
            if h.pb is None:
                h.pb = bytearray(mem[BASE:BASE + PSIZE])
            sp = R[12]
            ret = mem[sp] | mem[sp + 1] << 8
            c['copy'] += 1
            o = _orig_run(mem, R, ret, sp + 2)
            om = bytearray(o.memory[0:65536])
            pin = bytearray(mem)
            pin[BASE:BASE + PSIZE] = h.pb
            P0 = bytes(h.pages[0][:PSIZE])
            P1 = bytes(h.pages[1][:PSIZE])
            SPR = bytes(P0[i] & ~(h.pb[i] & P1[i]) & 255 for i in range(PSIZE))
            sim, nm, done = _patched_sim(patch, pin, R, h.pages, h.ns)
            try:
                _run_to(sim, ret, sp + 2)
            except Exception as e:      # noqa: BLE001
                h.fail('copy: patched code did not return', (str(e)[:80],))
                return
            if done() != 0:
                h.fail('copy: page B left at slot 1')
            pmem, pR = sim.memory, sim.registers
            h.tick('copy', pR[25] - R[25], o.registers[25] - R[25])
            for i in CMP:
                if o.registers[i] != pR[i]:
                    h.fail('copy: register %d differs' % i, (o.registers[i], pR[i]))
                    break
            lo = sp - DEAD
            bad = [a for a in range(hwaddr.ATTR, 0x10000) if om[a] != pmem[a] and not (lo <= a < sp)
                   and not (BASE <= a < BASE + PSIZE) and a not in site_bytes]
            if bad:
                h.fail('copy: memory differs', (['%04X' % a for a in bad[:4]], len(bad)))
            spx = _sprite_pixels(nm)
            c['sprites'] += len(nm.visible())
            c['sprite pixels'] += len(spx)
            masks = collections.Counter()
            for x, y in spx:
                if 0 <= x < 256 and 0 <= y < 192:
                    masks[(y, x >> 3)] |= 0x80 >> (x & 7)
            diff = 0
            for y in range(192):
                row = hwaddr.SCREEN + _rowaddr(y) if y < 128 else hwaddr.SCREEN + 0x1000 + _rowaddr(y - 128)
                for xb in range(32):
                    if pmem[row + xb] | masks.get((y, xb), 0) != om[row + xb]:
                        diff += 1
            c['screen bytes compared'] += hwaddr.SCREEN_SIZE
            if diff:
                h.fail('copy: the picture (ULA + sprites) differs', (diff,))
            # visible colour cells: the 8 x 8 cells of the play area that hold figure ink (the sprite pixels left after the
            # scenery in front); the ULA bitmap there must no longer hold it, or the cell's attribute would colour the figure
            cells, still, orig = set(), set(), set()
            for i in range(PSIZE):
                if SPR[i] and _in_play(i):
                    cell = (i >> 5 & 0xC0 | i >> 2 & 0x38) >> 3 | (i & 31) << 8
                    cells.add(cell)
                    if pmem[hwaddr.SCREEN + i] & SPR[i]:
                        still.add(cell)
                    if om[hwaddr.SCREEN + i] & SPR[i]:
                        orig.add(cell)
            c['visible cells checked'] += len(cells)
            c['visible cells still holding a figure colour'] += len(still)
            c['visible cells the original held'] += len(orig)
            bb = [i for i in range(PSIZE) if _in_play(i) and om[BASE + i] != (pmem[BASE + i] | SPR[i])]
            if bb:
                h.fail('copy: buffer is not the original minus the figures', (len(bb), ['%04X o%02X p%02X z%02X f%02X' % (
                    BASE + i, om[BASE + i], pmem[BASE + i], P0[i], P1[i]) for i in bb[:4]]))
            if any(h.pages[0][:PSIZE]) or any(b != 0xFF for b in h.pages[1][:PSIZE]):
                h.fail('copy: planes not cleared')
            h.pb = bytearray(pmem[BASE:BASE + PSIZE])
            h.ns = (bytearray(nm.pattern), [list(x) for x in nm.attrs])
            if collect and sum(1 for s in states if s[0] == 'copy') < 2 and len(spx):
                states.append(('copy', R, bytes(mem)))

        def window(h):
            R = list(h.R)
            mem = h.snap()
            sp = R[12]
            ret = mem[sp] | mem[sp + 1] << 8
            c['window'] += 1
            o = _orig_run(mem, R, ret, sp + 2)
            sim, nm, done = _patched_sim(patch, mem, R, h.pages, h.ns)
            _run_to(sim, ret, sp + 2)
            done()
            h.tick('window', sim.registers[25] - R[25], o.registers[25] - R[25])
            for i in CMP:
                if o.registers[i] != sim.registers[i]:
                    h.fail('window: register %d differs' % i)
                    break
            if any(o.memory[a] != sim.memory[a] for a in range(hwaddr.SCREEN, 0x10000) if not (sp - DEAD <= a < sp)
                   and a not in site_bytes):
                h.fail('window: memory differs')
            if nm.visible():
                h.fail('window: sprites still shown')
            h.ns = (bytearray(nm.pattern), [list(x) for x in nm.attrs])

    h = H()
    h.write_filter = set(range(BASE, BASE + PSIZE)) | site_bytes
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    return (c, dict(ex), states) if collect else (c, dict(ex))


def _in_play(i):
    """i = offset in the buffer / plane: inside rows y 32-127, bytes 1-30?"""
    a = i
    y = (a >> 5 & 0xC0) | (a >> 8 & 7) | (a >> 2 & 0x38)
    return PLAY_ROWS[0] <= y < PLAY_ROWS[1] and PLAY_COLS[0] <= (a & 31) < PLAY_COLS[1]


V_OVER, V_N = 0x3832, 0x3826   # not-address: the hooks' overflow counter and sprite count (asm V_OVER, V_N)
VARS = S('local.figure.vars')


def _pair(patch, state, mutate, pages=None):
    """Run the original and the patched hook from one state (mutate(mem, pages) changes both inputs first).
    -> (original sim, patched sim, nm, pages, return address, sp)"""
    kind, R, mem = state
    mem = bytearray(mem)
    pages = pages or [bytearray(patch.page), bytearray(patch.page_b)]
    pages[0][:PSIZE] = bytes(PSIZE)
    pages[1][:PSIZE] = b'\xFF' * PSIZE
    mutate(mem, pages)
    sp = R[12]
    ret = mem[sp] | mem[sp + 1] << 8
    o = _orig_run(mem, list(R), ret, sp + 2)
    sim, nm, done = _patched_sim(patch, mem, list(R), pages, (bytearray(hwaddr.BANK_SIZE), [[0] * 5 for _ in range(128)]))
    _run_to(sim, ret, sp + 2)
    return o, sim, nm, done, sp


def _differs(o, sim, sp, lo=hwaddr.SCREEN, skip=()):
    """-> failures comparing the registers and the memory of the original and the patched run."""
    bad = [i for i in CMP if o.registers[i] != sim.registers[i]]
    mem = [a for a in range(lo, 0x10000) if o.memory[a] != sim.memory[a] and not (sp - DEAD <= a < sp)
           and a not in SCRATCH and not any(x <= a < y for x, y in skip)]
    return bad, mem


def unit_tests(patch, states):
    """The patched sites hold their original bytes in the snapshot (apply refuses otherwise) and each hook's code is in
    both pages at the same place; then the paths the recording does not reach, run from its own states against the
    original: a fighter with y >= 128 (the original path, planes untouched), and a copier with ink in all 90 tiles
    (more than the 40 sprites: 40 shown, the rest counted). -> Counter (failures end in FAIL!)."""
    c = collections.Counter()
    a, b = patch.page, patch.page_b
    n = len(patch.code)
    c['code in both pages' + ('' if a[0x1000:0x1000 + n] == b[0x1000:0x1000 + n] else ' FAIL!')] += 1
    c['sites'] += len(patch.sites)
    c['states kept'] += len(states)
    sites = [(x, x + len(new)) for x, _o, new in patch.sites]
    plots = [s for s in states if s[0] == 'plot']
    copies = [s for s in states if s[0] == 'copy']
    for st in [x for x in plots if x[1][24] == PART][:2]:      # the opponent's entry (the player's entry sets y itself)
        def low(mem, pages):
            mem[VARS + 1] = 0x90                       # y >= 128: not in the planes
        o, sim, nm, done, sp = _pair(patch, st, low)
        pg = done()
        bad, mem = _differs(o, sim, sp, skip=sites)
        stray = any(sim.memory[0x2000 + i] for i in range(PSIZE)) if pg == 0 else True
        c['figure y>=128 cases' + ('' if not bad and not mem and not stray and not nm.visible() else ' FAIL!')] += 1
    for st in copies[:2]:
        def full(mem, pages):
            for i in range(PSIZE):
                if _in_play(i):
                    mem[BASE + i] = 0
                    pages[0][i] = 0xFF
        o, sim, nm, done, sp = _pair(patch, st, full)
        over, shown = sim.memory[V_OVER], len(nm.visible())
        done()
        bad, mem = _differs(o, sim, sp, lo=hwaddr.ATTR, skip=sites + [(BASE, BASE + PSIZE)])
        ok = not bad and not mem and shown == 40 and over == 50
        c['sprite overflow cases' + ('' if ok else ' FAIL!')] += 1
        c['overflow tiles counted'] += over
    def at_clock(site, k):
        """One hook run from a kept state entered at CPU clock k (NR 7): -> (NR 7 at its return, the state it leaves)."""
        kind = 'copy' if site == COPY or site == WINDOW else 'plot'
        st = next((x for x in states if x[0] == kind and (kind == 'copy' or x[1][24] == site)), None)
        if st is None:
            c['clock matrix: no state for %04X FAIL!' % site] += 1
            return k, None
        R, mem = list(st[1]), bytearray(st[2])
        R[24] = site
        sp = R[12]
        ret = mem[sp] | mem[sp + 1] << 8
        pages = [bytearray(patch.page), bytearray(patch.page_b)]
        pages[0][:PSIZE] = bytes(PSIZE)
        pages[1][:PSIZE] = b'\xFF' * PSIZE
        sim, nm, done = _patched_sim(patch, mem, R, pages, (bytearray(hwaddr.BANK_SIZE), [[0] * 5 for _ in range(128)]), speed=k)
        _run_to(sim, ret, sp + 2)
        done()
        m = bytearray(sim.memory[0:65536])
        m[sp - DEAD:sp] = bytes(DEAD)
        for a in SCRATCH:
            m[a] = 0
        m[0x3820] = 0                   # V_LATCH: the caller's clock, kept by design
        return nm.nr[7] & 3, (tuple(sim.registers[i] for i in CMP), hash(bytes(m)), tuple(map(tuple, nm.attrs[:40])))
    from .hooklib import every_site
    cc, _rows = every_site([PART, PLAYER, COPY, WINDOW], at_clock)
    for k, v in cc.items():
        c['clock matrix ' + k] += v
    if not c['figure y>=128 cases'] and not c['figure y>=128 cases FAIL!'] or not copies:
        c['unit cases need an opponent plot and a copy state FAIL!'] += 1
    return c


def _broken(patch, sym, new):
    q = copy.copy(patch)
    off = patch.syms[sym] - CODE_ORG
    code = bytearray(patch.code)
    code[off:off + len(new)] = new
    return Patch(patch.prof, bytes(code))


def negative_patches(patch):
    """Broken builds the verify must catch: the buffer not cut (AND -> NOP), B not mapped back, the plane page not used."""
    return [('buffer not cut', _broken(patch, 'neg_and', b'\x00')),
            ('B not mapped back', _broken(patch, 'neg_map', b'\x78\x00\x00\x47')),
            ('plot not moved into the plane', _broken(patch, 'neg_pl', b'\x78\x00\x00\x47')),
            ('attribute table pointer wrong', _broken(patch, 'neg_cm', b'\x21\x00\x00'))]


def pace_lines(c):
    """The pace and blitter numbers of one replay (per hook: calls a frame, T a call, bytes in loops; the worst frame)."""
    fr = max(c['frames'], 1)
    out = []
    for kind, what in (('part', 'plot (h_part / h_player; 2 plane runs for a fighter)'), ('copy', 'copier (h_copy)'),
                       ('window', 'window (h_window)')):
        n = c['calls ' + kind]
        out.append('%-34s %5d calls, %.2f a frame (worst %d in one frame), T a call: patched mean %d worst %d, original mean %d '
                   '(the whole routine to its return, Z80 T)' % (
                       what, n, n / fr, c['frame max calls ' + kind], c['T ' + kind] // max(n, 1), c['Tmax ' + kind],
                       c['T original ' + kind] // max(n, 1)))
    cp = max(c['calls copy'], 1)
    out.append('bytes in loops a copier call: cut %d (buffer AND plane 1, then plane 0 AND NOT buffer: 2 x %d), clear %d (plane 0 = 0), '
               'pattern upload %d (%d sprites a call, 128 OUT (0x5B) writes each), attribute upload %d (OTIR, 5 bytes a sprite); no LDIR or block copy in '
               'the hooks' % (
                   2 * LOOP_BYTES, LOOP_BYTES, LOOP_BYTES, c['sprites'] * 128 // cp, c['sprites'] // cp, c['sprites'] * 5 // cp))
    extra = c['T part'] + c['T copy'] + c['T window'] - c['T original part'] - c['T original copy'] - c['T original window']
    out.append('worst frame: %d T in hooked routines (patched; a frame is 69888 T at 3.5 MHz, 559104 at 28 MHz); hook overhead over the '
               'original, all frames: %d T (%.0f T a frame)' % (c['frame max T'], extra, extra / fr))
    return out


LOOP_BYTES = 8 * 128 + 8 * 256      # not-address: plane bytes one pass of the asm 'planes' loop visits (rows y 32-127)


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the part plotter run twice on two plane pages, the fighters as sprites over the scenery)' % NAME)
    ok, patch = build(str(z80), str(out), name, say)
    say('Colours   : %s' % '; '.join(COLOURS))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['plot checks'] or not c['sprite pixels']:
            fails['no figure plotted: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        missed = []
        negs = negative_patches(patch)
        for nm, q in negs:
            nc = verify(q, r, stop=min(quick or 700, 700))[0]
            if not any(k.endswith('!') for k in nc):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negs})
        runchecks.measured(runchecks.RUN, 'plot and copier events compared with the original',
                           c['plot checks'] + c['copy'], sum(v for k, v in c.items() if k.endswith('!')))
        method = ('at every copier call the 8 x 8 cells of the play area that hold figure ink (plane 0 left after the scenery in front) '
                  'are read in the patched machine\'s ULA bitmap and in the original\'s; the figure colour then comes from the sprite only')
        visiblecheck.report(runchecks.RUN, method, c['visible cells checked'],
                            c['visible cells still holding a figure colour'], c['visible cells the original held'])
        if c['visible cells still holding a figure colour'] or not c['visible cells the original held']:
            fails['visible colour cells'] = 1
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())), len(negs) - len(missed), len(negs)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, plots: player %d, opponent %d, scenery %d; %d copier calls, %d windows, %d sprites, '
            '%d sprite pixels -> %s' % (
                os.path.basename(str(r)), c['frames'], c['plot player'], c['plot opponent'], c['plot scenery'], c['copy'],
                c['window'], c['sprites'], c['sprite pixels'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('Visible   : method: %s; visible colour cells checked %d; cells still holding a figure colour %d; the original held %d' % (
            method, c['visible cells checked'], c['visible cells still holding a figure colour'], c['visible cells the original held']))
        for ln in pace_lines(c):
            say('Pace      : ' + ln)
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
