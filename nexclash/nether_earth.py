"""Nether Earth (Argus Press, 48K) - engine 'nether_earth': the map view's figures as hardware sprites.
Facts and design: games/nether_earth.md; hooks: asm/nether_earth_hooks.asm; the game's places: the sites table
docs/sites/nether_earth.json (no game address stands in this module; it registers by that table).

The game clears a 20 x 160 byte buffer, plots every map cell through one plotter (mask / graphic byte pairs, bottom
row first) and copies the buffer to the screen window. The figure callers of the plotter (view origin, marked cell,
robot part, shot) call a hook that makes the figure's 16 x 16 sprites (4-bit, hidden half) and then runs the plotter
with its store turned into a load: the buffer keeps the scenery. The JP to the copier calls a hook that copies, then
shows the half just made and hides the other.
"""
import collections
import json
import os

from . import figoutline, hwaddr, runchecks, sitetable, visiblecheck

T = sitetable.load('nether_earth')
S = T.site

ROM_ORG = 0x3800                # not-address: the hooks' start in alt ROM image 1: the 48K ROM's calculator tail below
FF_ORG = 0x386E                 # not-address: its free (FF) bytes from here; 0x3800-0x386D the game never runs or reads
LINE_T, FRAME_T = 224, 69888    # not-address: T a line, T a 48K frame (the frame interrupt at its start)
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
RAM = hwaddr.BANK_SIZE
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
NR_USER = 0x7F                  # not-address: NextReg user register 0 (sprites made, hidden half)
ZX = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]   # RRRGGGBB, bright * 8 + c
ATTR = hwaddr.SCREEN + hwaddr.SCREEN_SIZE
CLASS_NAMES = {1: 'origin figure', 2: 'marked-cell figure', 3: 'robot part', 4: 'shot'}
WIN = 160                       # not-address: the map window, 160 x 160 pixels
WIN_X0 = WIN_Y0 = 8             # not-address: its screen position

PLOT, WRITE = S('plotter.entry'), S('plotter.write')
FIG_ORIGIN, FIG_CELL, FIG_ROBOT, FIG_SHOT = S('local.fig.origin'), S('local.fig.cell'), S('local.fig.robot'), S('local.fig.shot')
COPYJUMP = S('local.view.copyjump')
CLS = S('local.screen_cls')
BUF = S('buffer.base')
BUF_END = BUF + 20 * WIN
TAIL_ADDR = S('start.tail')     # inside the map buffer, cleared at every redraw
SITES = {   # addr: (hook symbol, opcode, class)
    FIG_ORIGIN: ('e_fig', 0xCD, 1), FIG_CELL: ('e_fig', 0xCD, 2), FIG_ROBOT: ('e_fig', 0xCD, 3),
    FIG_SHOT: ('e_fig', 0xCD, 4), COPYJUMP: ('e_commit', 0xC3, 0), CLS: ('e_cls', 0xC3, 0),
}
FIGS = (FIG_ORIGIN, FIG_CELL, FIG_ROBOT, FIG_SHOT)
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
# all but R (15), T, MEMPTR: the game's one LD A,R is the tape loader's border colour (games/nether_earth.md)
CMP = [i for i in list(range(0, 24)) + [26, 27] if i != 15]
INT_LINE, NLINES, GUARD = 248, 312, 44     # not-address: the hooks' interrupt line, lines a frame, the 28 MHz copy's guard
NO_OUTLINE = b'\xAF\x00'                  # XOR A / NOP at g_add.neg_ol: paper pixels see-through (no mask surround)
CELL_PAGE = 26                  # not-address: the cell page (bank 13's first half) the hooks map at MMU slot 5
CELLS = 0xA000                  # not-address: slot 5's address
GAME_MMU5 = 5                   # not-address: slot 5's page in the game's 48K mapping
SCR_PAGE = 25                   # not-address: the scratch page (bank 12's second half) the hooks map at MMU slot 2
SCR = 0x4000                    # not-address: slot 2's address
PAGE_CODE = 0x5C00              # not-address: the page code's address at slot 2 (scratch offset 0x1C00)
GAME_MMU2 = 10                  # not-address: slot 2's page in the game's 48K mapping


def _profile_path():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', 'nether_earth.json')


def load_profile():
    with open(_profile_path()) as f:
        return json.load(f)


def is_nether_earth(snap):
    return T.accepts(snap)


class Patch:
    name = 'Nether Earth map figures -> hardware sprites (alt ROM hooks; the plotter keeps the scenery only)'

    def __init__(self, prof=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.page_code = bytes.fromhex(h['page'])
        if PAGE_CODE + len(self.page_code) > SCR + 0x2000:
            raise ValueError('scratch page code too long')
        scr = bytearray(0x2000)
        scr[PAGE_CODE - SCR:PAGE_CODE - SCR + len(self.page_code)] = self.page_code
        self.scratch = bytes(scr) + bytes(0x2000)    # pages 25 (the code, the rest zero: no group open) and 26 (cells)
        self.setup_call = SETUP_ORG
        self.hook_page_data = b''
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True       # 0x5B00 is the map buffer: NEXLOAD's bytes there put back
        self.tail_addr = TAIL_ADDR
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[FF_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        altpage = bytearray(rom[0x2000:RAM])
        altpage[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(altpage)
        self.sites = [(a, None, bytes([op]) + self.syms[sym].to_bytes(2, 'little')) for a, (sym, op, _) in SITES.items()]
        self.extra_banks = {}

    def banks(self):
        return {12: self.page + self.scratch[:0x2000], 13: self.scratch[0x2000:] + bytes(0x2000)}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Nether Earth patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                 # the sites table reads a 64K memory and the machine type
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Nether Earth dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])
        self.extra_banks = self.banks()


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    bad += check(plain, z80, None, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, TAIL_ADDR, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    bad2 += check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    # the NXC option 'No figure outlines' (nexclash/figoutline): the same hooks with the mask surround left see-through
    nol = _with(patch, {'g_add.neg_ol': NO_OUTLINE})
    nofile = os.path.join(out, name + '_nooutline.nex')
    conv = zt.convert(z80, nofile, TAIL_ADDR, True, quiet=True, patch=nol, keep_printer_buffer=True)
    bad3 = check(nofile, z80, nol, (conv[1], conv[1] + len(conv[2])))
    bad3 += check(nofile, z80, nol, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('No outline: %s  %s  boot %s (NXC option: %s)' % (os.path.basename(nofile), md5(nofile),
                                                          'OK' if not bad3 else 'MISMATCH %s' % str(bad3[:3])[:200], figoutline.MENU))
    return not bad and not bad2 and not bad3, patch


# ---------------------------------------------------------------------------------------------
# machines: the original and the patched game (alt ROM image under 0x4000, the Next model)
# ---------------------------------------------------------------------------------------------

def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:RAM] = patch.page
    return bytes(alt)


def _nm():
    from .hooklib import NextModel
    from skoolkit.simulator import Simulator
    nm = NextModel(Simulator(bytearray(65536), {}), speed=0)
    nm.nr[NR_USER] = 0
    nm.nr[0x52], nm.nr[0x55] = GAME_MMU2, GAME_MMU5
    nm.scratch, nm.mapped, nm.mapped5, nm.expect = bytearray(0x4000), False, False, None  # not-address: 16K, the two 8K hook pages (25, 26)
    inner = nm.nextreg

    def nextreg(reg, v):            # MMU slot 2 / 5: the scratch / cell page in, or the game's page back
        if reg in (0x52, 0x55):
            lo, base, page, game, key = ((0, SCR, SCR_PAGE, GAME_MMU2, 'mapped') if reg == 0x52 else
                                         (0x2000, CELLS, CELL_PAGE, GAME_MMU5, 'mapped5'))
            want = v == page
            if want != getattr(nm, key):
                m = nm.sim.memory
                keep = bytes(m[base:base + 0x2000])
                m[base:base + 0x2000] = nm.scratch[lo:lo + 0x2000]
                nm.scratch[lo:lo + 0x2000] = keep
                setattr(nm, key, want)
            elif v not in (page, game):
                nm.c['slot %d page unknown' % (reg - 0x50)] += 1
        inner(reg, v)
    nm.nextreg = nextreg
    return nm


def _bind(nm, sim):
    from .z80n import install
    from skoolkit.simutils import T as TREG
    nm.real = nm.now()
    nm.sim, nm.R = sim, sim.registers
    nm.t_last = sim.registers[TREG]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


def _run(sim, stop, sp=None, limit=2000000, isr=None):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop or (sp is not None and R[12] != sp):
        if isr is not None and R[24] == isr[0] and R[12] == isr[1]:
            return True
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


STUB_SP = 0xFFF0                # not-address: the stack of the verifier's own machine for the setup run
STUB_RET = 0xFFFE               # not-address: the setup run's return address (verifier machine)


def setup_machine(patch):
    """The Next model as the stub's setup call leaves it."""
    from skoolkit.simulator import Simulator
    nm = _nm()
    nm.palette = {}
    inner, at = nm.nextreg, {'i': 0}

    def nextreg(reg, v):            # the first sprite palette (0x43 = 0x20, auto-increment), for the colour checks
        if reg == 0x40:
            at['i'] = v
        elif reg == 0x41 and nm.nr.get(0x43, 0) & 0x70 == 0x20:
            nm.palette[at['i']] = v
            at['i'] = (at['i'] + 1) & 255
        inner(reg, v)
    nm.nextreg = nextreg
    mem = bytearray(65536)
    mem[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
    sim = Simulator(mem, {'SP': STUB_SP, 'PC': SETUP_ORG})
    _bind(nm, sim)
    mem[STUB_SP - 2], mem[STUB_SP - 1] = STUB_RET & 255, STUB_RET >> 8
    sim.registers[12] = STUB_SP - 2
    _run(sim, STUB_RET, None, 200000)
    nm.set_speed(0)
    nm.scratch = bytearray(patch.scratch)
    nm.expect = _blank()
    return nm


def _blank():
    """The window as the sprite layer should show it: (kind 1 ink / 2 paper / 0 none, Spectrum colour) per pixel."""
    return [bytearray(WIN * WIN), bytearray(WIN * WIN)]


def _orig(mem, R, pc, stop, sp=None, buf=None):
    """The original from this state to stop; buf: the buffer's bytes replaced first. -> (registers, memory)."""
    from skoolkit.simulator import Simulator
    from . import simpool
    m = bytearray(mem)
    if buf is not None:
        m[BUF:BUF_END] = bytes([buf]) * (BUF_END - BUF)
    r = list(R)
    r[24] = pc
    sim = simpool.machine(Simulator, m, r, slot='o', copy=True)
    t0 = sim.registers[25]
    if not _run(sim, stop, sp):
        return None, None
    _orig.cost = sim.registers[25] - t0         # T of the original over the same stretch
    return list(sim.registers), bytes(sim.memory)


def _at_line(nm, R):
    """The Next model's clock put at this state's place in the frame: line 0 the first ULA row, the frame interrupt at
    the start of line INT_LINE (the replay's T counter starts at each frame's interrupt)."""
    nm.real, nm.t_last = float(INT_LINE * LINE_T + R[25] % FRAME_T), nm.R[25]


def _patched(patch, alt, nm, mem, R, pc, stop, sp=None, speed=0, isr=None):
    from skoolkit.simulator import Simulator
    from . import simpool
    m = bytearray(mem)
    m[0:hwaddr.SCREEN] = alt
    for a, old, new in patch.sites:
        m[a:a + len(new)] = new
    r = list(R)
    r[24] = pc
    sim = simpool.machine(Simulator, m, r, slot='p', copy=True)
    _bind(nm, sim)
    nm.set_speed(speed)
    t0, p0 = nm.now(), nm.c['pattern bytes']
    if not _run(sim, stop, sp, isr=isr):
        return None, None
    if nm.mapped:
        nm.c['slot 2 left on the scratch page'] += 1
        nm.nextreg(0x52, GAME_MMU2)
    if nm.mapped5:
        nm.c['slot 5 left on the cell page'] += 1
        nm.nextreg(0x55, GAME_MMU5)
    nm.cost = (nm.now() - t0, nm.c['pattern bytes'] - p0)      # (T at 3.5 MHz, pattern bytes) of this hook run
    return list(sim.registers), bytes(sim.memory)


def _dead(a, sp):
    return 0 < (sp - a) & 0xFFFF <= 64


def figure_truth(mem, R, pc):
    """What the original plotter makes of this figure, per window pixel: 1 ink (graphic 1), 2 black (mask 0, graphic
    0), 0 see-through - from two runs of the original on an all-0 and an all-1 buffer."""
    _, m0 = _orig(mem, R, pc, pc + 3, buf=0)
    _, m1 = _orig(mem, R, pc, pc + 3, buf=255)
    t = bytearray(WIN * WIN)
    for i in range(BUF_END - BUF):
        a, b = m0[BUF + i], m1[BUF + i]
        if a == 0 and b == 255:
            continue
        y, x0 = divmod(i, 20)
        for k in range(8):
            bit = 0x80 >> k
            t[y * WIN + x0 * 8 + k] = 1 if a & bit else (2 if not b & bit else 0)
    return t


def figure_colour(mem, truth):
    """The hook's colour rule from the screen at this moment: the colour cells under the figure's visible bytes (window
    bytes with any figure pixel; bottom row first, left to right, as the hook counts the data), black cells (ink = paper
    = 0) left out, at most 3 kinds, the most common, the first seen on a tie; none -> 0. -> attribute (flash off)."""
    kinds = []
    for y in range(WIN - 1, -1, -1):
        for j in range(20):
            if not any(truth[y * WIN + j * 8:y * WIN + j * 8 + 8]):
                continue
            a = mem[ATTR + ((y + WIN_Y0) >> 3) * 32 + j + 1] & 0x7F
            if not a & 0x3F:
                continue
            for k in kinds:
                if k[0] == a:
                    k[1] += 1
                    break
            else:
                if len(kinds) < 3:
                    kinds.append([a, 1])
    best = [0, 0]
    for k in kinds:
        if k[1] > best[1]:
            best = k
    return best[0]


def shown_colour(mem, i, v):
    """The Spectrum colour (bright * 8 + c) the ORIGINAL shows at window pixel i for a figure pixel v (1 ink, 2 paper)."""
    a = mem[ATTR + ((i // WIN + WIN_Y0) >> 3) * 32 + (i % WIN + WIN_X0) // 8]
    return (a >> 3 & 8) | (a & 7 if v == 1 else a >> 3 & 7)


def sprite_colour(nib, pal):
    """A sprite pixel's Spectrum colour under the setup palette: offset = bright * 8 + ink; 1 the ink, 2 + p paper p."""
    return pal if nib == 1 else (pal & 8) | (nib - 2)


def sprite_pixels(nm, sprites):
    """The window pixels of these sprites (4-bit patterns, later sprite on top) -> (nibbles, palette offsets)."""
    t, pal = bytearray(WIN * WIN), bytearray(WIN * WIN)
    for s in sorted(sprites):
        a = nm.attrs[s]
        x = a[0] + ((a[2] & 1) << 8) - 32 - WIN_X0
        y = a[1] + ((a[4] & 1) << 8 if a[3] & 0x40 else 0) - 32 - WIN_Y0
        p = (a[3] & 63) * 2 + (a[4] >> 6 & 1)
        for cy in range(16):
            for cx in range(16):
                v = nm.pattern[p * 128 + cy * 8 + cx // 2]
                v = v >> 4 if not cx & 1 else v & 15
                X, Y = x + cx, y + cy
                if v and 0 <= X < WIN and 0 <= Y < WIN:
                    t[Y * WIN + X], pal[Y * WIN + X] = v, a[2] >> 4
    return t, pal


def _mem_diff(mo, mp, sp, patch, buf_ok=None):
    """Addresses where the patched memory differs from the original's, past the ROM, the patched sites, dead stack and
    (buf_ok) the buffer bytes the hook leaves unwritten on purpose."""
    skip = {a + k for a, old, new in patch.sites for k in range(len(new))}
    out = []
    for a in range(hwaddr.SCREEN, 65536):
        if mo[a] != mp[a] and a not in skip and not _dead(a, sp):
            if buf_ok is not None and BUF <= a < BUF_END and mp[a] == buf_ok[a]:
                continue
            out.append(a)
    return out


def event(patch, alt, nm, pc, mem, R, c, speed=0):
    """One hook site from this state: the original and the patched code; -> failures."""
    fl = []
    if nm.frozen is None:
        _at_line(nm, R)
    if pc in FIGS:
        n0 = nm.nr.get(NR_USER, 0)
        ro, mo = _orig(mem, R, pc, pc + 3)
        nm.orig_cost = getattr(_orig, 'cost', 0)
        if ro is None:
            return ['original plotter never returned']
        vec = R[14] << 8 | 0xFF                 # I: the game's IM 2 vector table
        isr = (mem[vec] | mem[(vec + 1) & 0xFFFF] << 8, (R[12] - 2) & 0xFFFF)
        reads, inner = [], nm.read_port

        def read_port(regs, port):              # when the hook reads the video line, and its IFF then
            v = inner(regs, port)
            if port == hwaddr.PORT_NEXT_REG_DATA and nm.sel == 0x1F:
                reads.append((nm.now(), nm.R[26]))
            return v
        nm.read_port = read_port
        try:
            rp, mp = _patched(patch, alt, nm, mem, R, pc, pc + 3, speed=speed, isr=isr)
        finally:
            del nm.read_port
        if rp is None:
            return ['patched figure never returned']
        # the frame interrupt's line (INT_LINE) between the hook's first and last line reads, interrupts off: it would
        # be lost; with the caller's interrupts on the hook must take it at its exit (the game counts passes in them)
        replay = rp[24] == isr[0] and rp[12] == isr[1]
        if len(reads) < 2:
            fl.append('figure hook without its two video line reads')
        else:
            (t0, i0), (t1, i1) = reads[0], reads[-1]
            k = lambda t: int((t - INT_LINE * LINE_T) // FRAME_T)
            came = k(t1) > k(t0)
            if i0 or i1:
                fl.append('figure hook read the video line with interrupts on')
            want = bool(R[26]) and came
            if replay != want:
                fl.append('figure interrupt %s (caller IFF %d, the interrupt line %s in the window)' % (
                    'taken when none was lost' if replay else 'lost, not taken at the exit', R[26], 'came' if came else 'not'))
            if came:
                c['figure windows over the interrupt line'] += 1
        if replay:
            c['figure interrupts taken at the exit'] += 1
            if rp[26]:
                fl.append('figure interrupt taken with interrupts on')
            rp[24], rp[12], rp[26] = pc + 3, (rp[12] + 2) & 0xFFFF, R[26]
        bad = [i for i in CMP if ro[i] != rp[i]]
        if bad:
            fl.append('figure registers differ: %s' % [(i, ro[i], rp[i]) for i in bad[:4]])
        diff = _mem_diff(mo, mp, R[12], patch, buf_ok=mem)
        if diff:
            fl.append('figure memory differs at %s' % ['%04X' % a for a in diff[:6]])
        if any(mp[a] != mem[a] for a in range(BUF, BUF_END)):
            fl.append('figure pixels written to the buffer')
        n1 = nm.nr.get(NR_USER, 0)
        half = 64 if n1 & 0x80 else 0
        made = range(half + (n0 & 0x7F), half + (n1 & 0x7F))       # an earlier group's cells closed by this figure
        truth = figure_truth(mem, R, pc)
        at = figure_colour(mem, truth)
        want = lambda v: (at >> 3 & 8) | (at & 7 if v == 1 else at >> 3 & 7)
        ek, ec = nm.expect                      # the sprite layer at the next commit: this figure over the earlier ones
        for i in range(WIN * WIN):
            if truth[i]:
                ek[i], ec[i] = truth[i], want(truth[i])
        if any(nm.attrs[s][3] & 0x80 for s in made):
            fl.append('figure made a sprite shown before the commit')
        got = bytearray(1 if v == 1 else (2 + ((at >> 3) & 7) if v else 0) for v in truth)
        pal = bytearray([at >> 3 & 8 | at & 7]) * (WIN * WIN)
        wrong = []
        cells = set()
        for i in range(WIN * WIN):
            if truth[i]:
                cells.add((i // WIN + WIN_Y0) >> 3 << 5 | (i % WIN + WIN_X0) >> 3)
                a = mem[ATTR + ((i // WIN + WIN_Y0) >> 3) * 32 + (i % WIN + WIN_X0) // 8]
                if a & 0x3F:
                    c['colour pixels (non-black cells)'] += 1
                    if sprite_colour(got[i], pal[i]) != shown_colour(mem, i, truth[i]):
                        c['colour pixels unlike their own cell (figure spans cells)'] += 1
        c['visible colour cells checked'] += len(cells)
        c['visible colour cells a converted plot wrote'] += sum(1 for k in cells if mp[ATTR + k] != mem[ATTR + k])
        c['visible colour cells the original plot wrote'] += sum(1 for k in cells if mo[ATTR + k] != mem[ATTR + k])
        c['figures checked'] += 1
        c['figure pixels compared'] += sum(1 for v in truth if v)
        c['sprites made'] += len(made)
        c['max sprites a frame'] = max(c['max sprites a frame'], n1 & 0x7F)
    elif pc == COPYJUMP:
        sp = R[12]
        ret = mem[sp] | mem[(sp + 1) & 0xFFFF] << 8
        n0 = nm.nr.get(NR_USER, 0)
        ro, mo = _orig(mem, R, pc, ret, (sp + 2) & 0xFFFF)
        nm.orig_cost = getattr(_orig, 'cost', 0)
        if ro is None:
            return ['original copier never returned']
        seen, inner = {}, nm.read_port
        writes, nr_inner, late = [], nm.nextreg, []
        vec = R[14] << 8 | 0xFF
        isr = (mem[vec] | mem[(vec + 1) & 0xFFFF] << 8, sp)

        def read_port(regs, port):              # the video line as the hook reads it (NR 0x1E, then 0x1F)
            v = inner(regs, port)
            if port == hwaddr.PORT_NEXT_REG_DATA and nm.sel in (0x1E, 0x1F):
                if len(writes) <= 1:            # before the copy: its speed
                    seen[nm.sel] = v
                elif nm.sel == 0x1F:            # after it: the window with interrupts off
                    late.append((nm.now(), nm.R[26]))
            return v

        def nextreg(reg, v):                    # the hook's NextReg writes in order (the copy's speed below)
            writes.append((reg, v))
            nr_inner(reg, v)
        nm.read_port, nm.nextreg = read_port, nextreg
        try:
            rp, mp = _patched(patch, alt, nm, mem, R, pc, ret, (sp + 2) & 0xFFFF, speed=speed, isr=isr)
        finally:
            del nm.read_port
            nm.nextreg = nr_inner
        if rp is None:
            return ['patched commit never returned']
        replay = rp[24] == isr[0] and rp[12] == isr[1]
        if len(late) < 2:
            fl.append('commit without its two video line reads after the copy')
        else:
            k = lambda t: int((t - INT_LINE * LINE_T) // FRAME_T)
            came = k(late[-1][0]) > k(late[0][0])
            if late[0][1] or late[-1][1]:
                fl.append('commit read the video line with interrupts on')
            if replay != (bool(R[26]) and came):
                fl.append('commit interrupt %s (caller IFF %d, the interrupt line %s in the window)' % (
                    'taken when none was lost' if replay else 'lost, not taken at the exit', R[26], 'came' if came else 'not'))
            if came:
                c['commit windows over the interrupt line'] += 1
        if replay:
            c['commit interrupts taken at the exit'] += 1
            if rp[26]:
                fl.append('commit interrupt taken with interrupts on')
            rp[24], rp[12], rp[26] = ret, (sp + 2) & 0xFFFF, R[26]
        bad = [i for i in CMP if ro[i] != rp[i]]
        if bad:
            fl.append('commit registers differ: %s' % [(i, ro[i], rp[i]) for i in bad[:4]])
        diff = _mem_diff(mo, mp, sp, patch)
        if diff:
            fl.append('commit memory differs at %s' % ['%04X' % a for a in diff[:6]])
        half = 64 if n0 & 0x80 else 0
        shown = {s for s, a in enumerate(nm.attrs) if a[3] & 0x80}
        k = len(shown)
        if shown != set(range(half, half + k)):
            fl.append('commit shows %d sprites, not the hidden half\'s first %d' % (k, k))
        c['sprites made'] += k - (n0 & 0x7F)
        c['max sprites a frame'] = max(c['max sprites a frame'], k)
        if k == 64:
            c['half full'] += 1
        # the sprite layer against every figure since the last commit, in order (later over earlier), and its colour
        ek, ec = nm.expect
        got, pal = sprite_pixels(nm, shown)
        kind = [0, 1] + [2] * 14                # pattern value -> 1 ink, 2 paper
        wrong = [i for i in range(WIN * WIN) if ek[i] != kind[got[i]]]
        wset = set(wrong)
        cwrong = [i for i in range(WIN * WIN) if ek[i] and i not in wset and sprite_colour(got[i], pal[i]) != ec[i]]
        if wrong:
            i = wrong[0]
            fl.append('commit pixels differ: %d, first at x %d y %d (figures %d, sprites %d)' % (
                len(wrong), i % WIN, i // WIN, ek[i], got[i]))
        if cwrong:
            i = cwrong[0]
            fl.append('commit colour differs: %d pixels, first at x %d y %d (rule %d, sprite %d)' % (
                len(cwrong), i % WIN, i // WIN, ec[i], sprite_colour(got[i], pal[i])))
        c['commit pixels compared'] += sum(1 for v in ek if v)
        nm.expect = _blank()
        if nm.nr.get(NR_USER, 0) != (0x80 if not half else 0):
            fl.append('commit left the user register at %02X' % nm.nr.get(NR_USER, 0))
        if not nm.nr.get(0x15, 0) & 1:
            fl.append('commit left the sprite layer off')
        if not nm.nr.get(0x15, 0) & 0x40:
            fl.append('commit puts earlier figures in front (NR 0x15 bit 6 clear: sprite 0 on top)')
        if speed == 0 and nm.cost:
            # the speed in effect during the copy: the NR 0x07 value before the one written after it (the last before
            # g_flush maps slot 2); the hook's cost as a fallback (the cell uploads after the copy count in it)
            i52 = next((i for i, (r_, _v) in enumerate(writes) if r_ == 0x52), None)
            pre = [v for r_, v in writes[:i52] if r_ == 0x07] if i52 is not None else []
            fast = (pre[-2] & 3) == 3 if len(pre) >= 2 else nm.cost[0] < 0.5 * nm.orig_cost
            c['commit copies at 28 MHz' if fast else 'commit copies at the caller\'s speed (interrupt near)'] += 1
            line = seen.get(0x1E, 1) << 8 | seen.get(0x1F, 0)
            near = 0 < INT_LINE - line <= GUARD
            if 0x1E not in seen:
                fl.append('commit copy without reading the video line')
            elif fast and near:
                fl.append('commit copy at 28 MHz %d lines before the interrupt (the game\'s handler would run at 28 MHz)' % (INT_LINE - line))
            elif not fast and not near:
                fl.append('commit copy not at 28 MHz at line %d' % line)
        c['commits checked'] += 1
    elif pc == CLS:
        ro, mo = _orig(mem, R, pc, pc + 3)
        nm.orig_cost = getattr(_orig, 'cost', 0)
        rp, mp = _patched(patch, alt, nm, mem, R, pc, pc + 3, speed=speed)
        if ro is None or rp is None:
            return ['screen clear never reached its LD HL']
        bad = [i for i in CMP if ro[i] != rp[i]]
        if bad:
            fl.append('clear registers differ: %s' % [(i, ro[i], rp[i]) for i in bad[:4]])
        diff = _mem_diff(mo, mp, R[12], patch)
        if diff:
            fl.append('clear memory differs at %s' % ['%04X' % a for a in diff[:6]])
        if nm.nr.get(0x15, 0) & 1:
            fl.append('screen clear left the sprite layer on')
        c['clears checked'] += 1
    if nm.nr[7] & 3 != speed:
        fl.append('exit speed %d, entered at %d' % (nm.nr[7] & 3, speed))
    for k in ('slot 2 left on the scratch page', 'slot 2 page unknown', 'slot 5 left on the cell page',
              'slot 5 page unknown'):
        if nm.c.pop(k, 0):
            fl.append('hook ' + k)
    cost = getattr(nm, 'cost', None)
    if cost:
        n = HOOK_NAMES[pc]
        c['cost %s calls' % n] += 1
        c['cost %s T' % n] += int(cost[0])
        c['cost %s orig T' % n] += int(getattr(nm, 'orig_cost', 0))
        c['cost %s pattern bytes' % n] += cost[1]
        c['cost %s worst T' % n] = max(c['cost %s worst T' % n], int(cost[0]))
        c['frame T'] += int(cost[0])
        nm.cost = None
    return fl


HOOK_NAMES = {FIG_ORIGIN: 'figure', FIG_CELL: 'figure', FIG_ROBOT: 'figure', FIG_SHOT: 'figure', COPYJUMP: 'commit', CLS: 'clear'}


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (the original); at every hook site the original and the patched code from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = collections.defaultdict(list)
    alt = _alt(patch)
    nm = setup_machine(patch)
    st = {'frame': 0, 'buf': None, 'over': 0, 'calls': collections.Counter()}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_frame_end(sim):
        st['frame'] += 1
        c['worst frame hook T'] = max(c['worst frame hook T'], c['frame T'])
        c['frame T'] = 0
        for n, k in st['calls'].items():
            c['cost %s worst calls a frame' % n] = max(c['cost %s worst calls a frame' % n], k)
        st['calls'].clear()
        # default 5: the sprites must not stay over the window while something else covers it (a menu, another screen)
        shown = nm.nr.get(0x15, 0) & 1 and any(a[3] & 0x80 for a in nm.attrs)
        if st['buf'] is not None and shown:
            m = sim.memory
            cover = any(bytes(m[a:a + 20]) != st['buf'][y * 20:y * 20 + 20]
                        for y, a in ((y, hwaddr.SCREEN | (y + 8 & 0xC0) << 5 | (y + 8 & 7) << 8 | (y + 8 & 0x38) << 2 | 1)
                                     for y in range(0, WIN, 8)))
            st['over'] = st['over'] + 1 if cover else 0
            if st['over'] == 3:                 # 1-2 frames: a copy in progress at the frame's end
                fail('sprites shown over a covered map window', ())
        else:
            st['over'] = 0
        if progress and st['frame'] % 2000 == 0:
            progress(st['frame'], c)

    def on_pc(pc, sim):
        m = sim.memory
        mem = bytes(m[0:65536])
        R = list(sim.registers)
        st['calls'][HOOK_NAMES[pc]] += 1
        if pc == COPYJUMP:
            st['buf'] = mem[BUF:BUF_END]
        if collect and len(states[pc]) < collect:
            states[pc].append((R, mem, dict(nm.nr), [list(a) for a in nm.attrs], bytes(nm.pattern),
                               bytes(nm.scratch), [bytes(x) for x in nm.expect]))
        for f in event(patch, alt, nm, pc, mem, R, c):
            fail(f.split(':')[0][:60], ('%04X' % pc, f[:160]))

    n, err = rzx.trace(rzx_path, set(SITES), on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return c, ex, states


# ---------------------------------------------------------------------------------------------
# unit cases and negative controls
# ---------------------------------------------------------------------------------------------

def _restore_nm(nm, nr, attrs, pattern, scratch=None, expect=None):
    nm.nr = dict(nr)
    nm.attrs = [list(a) for a in attrs]
    nm.pattern = bytearray(pattern)
    nm._shown = None
    if scratch is not None:
        nm.scratch = bytearray(scratch)
        nm.mapped = nm.mapped5 = False
    nm.expect = [bytearray(x) for x in expect] if expect is not None else _blank()


def unit_tests(patch, states):
    """Every site at the four clocks from captured states (same sprites, exit speed = entry); a figure into a full
    half (nothing past sprite 63 of the half)."""
    from .hooklib import every_site
    u = collections.Counter()
    alt = _alt(patch)
    nm = setup_machine(patch)
    first = {pc: v[0] for pc, v in states.items() if v}
    want = {16 * b + 1: ZX[b] for b in range(16)}
    want.update({16 * b + 2 + p: ZX[(b & 8) | p] for b in range(16) for p in range(8)})
    u['palette case %s' % ('ok' if all(nm.palette.get(k) == v for k, v in want.items()) else 'FAIL!')] += 1
    for pc in [p for p in FIGS if p in first]:         # the colour rule on made-up cells: mixed kinds, black, bright, flash
        for pat in ((0x70, 0x41, 0x00, 0x71), (0x00, 0x00, 0x00, 0x00), (0x0E, 0xB9, 0x47, 0x0E)):
            R, mem, nr, attrs, pc_pat, scr, exp = first[pc]
            m = bytearray(mem)
            for r in range(24):
                for col in range(32):
                    m[ATTR + r * 32 + col] = pat[(r + col) % 4]
            _restore_nm(nm, nr, attrs, pc_pat, scr, exp)
            fl = event(patch, alt, nm, pc, bytes(m), R, collections.Counter())
            u['colour rule case %s' % ('FAIL!' if fl else 'ok')] += 1

    def run(pc, k):
        R, mem, nr, attrs, pat, scr, exp = first[pc]
        _restore_nm(nm, nr, attrs, pat, scr, exp)
        cc = collections.Counter()
        fl = event(patch, alt, nm, pc, mem, R, cc, speed=k)
        return nm.nr[7] & 3, (tuple(fl), tuple(tuple(a) for a in nm.attrs), bytes(nm.pattern), bytes(nm.scratch))
    cm, rows = every_site(sorted(first), run)
    for r in rows:
        u['clock case ok' if r['ok'] else 'clock case FAIL!'] += 1
    for k, v in cm.items():
        if k.endswith('!'):
            u['clock: ' + k[:-1] + ' FAIL!'] += v
    for pc in sorted(first):
        R, mem, nr, attrs, pat, scr, exp = first[pc]
        _restore_nm(nm, nr, attrs, pat, scr, exp)
        fl = event(patch, alt, nm, pc, mem, R, collections.Counter())
        u['site %04X case %s' % (pc, 'FAIL!' if fl else 'ok')] += 1
    if COPYJUMP in first:                       # the copy's speed by the video line: near the interrupt and away from it
        for line, want in ((INT_LINE - 20, 'near'), (INT_LINE - GUARD + 4, 'near'), (100, 'far'), (INT_LINE + 10, 'far')):
            R, mem, nr, attrs, pat, scr, exp = first[COPYJUMP]
            _restore_nm(nm, nr, attrs, pat, scr, exp)
            nm.frozen = line                        # the line counter held at this line
            cc = collections.Counter()
            fl = event(patch, alt, nm, COPYJUMP, mem, R, cc)
            nm.frozen = None
            got = 'fast' if cc['commit copies at 28 MHz'] else 'near'
            ok = not fl and (got == 'near') == (want == 'near')
            u['copy speed case %s' % ('ok' if ok else 'FAIL!')] += 1
    for pc in [p for p in FIGS if p in first and COPYJUMP in first]:
        # a figure into a half with one sprite free, then the commit: its group's cells past the 64th are left out
        R, mem, nr, attrs, pat, scr, exp = first[pc]
        nr = dict(nr)
        nr[NR_USER] = (nr.get(NR_USER, 0) & 0x80) | 63
        _restore_nm(nm, nr, attrs, pat, scr, exp)
        before = [list(a) for a in nm.attrs]
        half = 64 if nr[NR_USER] & 0x80 else 0
        event(patch, alt, nm, pc, mem, R, collections.Counter())
        R2, mem2 = first[COPYJUMP][0], first[COPYJUMP][1]
        event(patch, alt, nm, COPYJUMP, mem2, R2, collections.Counter())
        over = [s for s in range(128) if nm.attrs[s] != before[s] and not half <= s < half + 64 and nm.attrs[s][3] & 0x80]
        ok = not over and sum(1 for a in nm.attrs if a[3] & 0x80) <= 64
        u['full half case %s' % ('ok' if ok else 'FAIL!')] += 1
    for pc in [p for p in FIGS if p in first and COPYJUMP in first]:
        # the same figure 30 times into one group (a busy redraw): the repeats reuse its cells, no new sprite; without
        # the reuse 30 copies need more than the half's 64 sprites and the commit loses pixels
        R, mem, nr, attrs, pat, scr, exp = first[pc]
        nr = dict(nr)
        nr[NR_USER] = nr.get(NR_USER, 0) & 0x80
        _restore_nm(nm, nr, attrs, pat, bytes(patch.scratch), None)
        counts = []
        for k in (1, 30):
            for _ in range(k):
                event(patch, alt, nm, pc, mem, R, collections.Counter())
            fl = event(patch, alt, nm, COPYJUMP, first[COPYJUMP][1], first[COPYJUMP][0], collections.Counter())
            counts.append((sum(1 for a in nm.attrs if a[3] & 0x80), not [f for f in fl if 'pixels' in f or 'colour' in f]))
            _restore_nm(nm, nr, attrs, pat, bytes(patch.scratch), None)
        ok = counts[0][0] == counts[1][0] and counts[0][1] and counts[1][1]
        u['same figure 30 times reuses its sprites case %s' % ('ok' if ok else 'FAIL!')] += 1
    if COPYJUMP in first:
        # the screen clear from a commit's state with the sprite layer on: the layer goes off (also where the
        # recording window has no clear)
        R, mem, nr, attrs, pat, scr, exp = first[COPYJUMP]
        nr = dict(nr)
        nr[0x15] = nr.get(0x15, 0) | 1
        _restore_nm(nm, nr, attrs, pat, bytes(patch.scratch), None)
        fl = event(patch, alt, nm, CLS, mem, R, collections.Counter())
        u['clear case %s' % ('FAIL!' if fl else 'ok')] += 1
    return u


def _with(patch, puts):
    """The patch with these hook bytes replaced: {symbol: bytes} (symbol + n: an offset)."""
    import copy
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    syms = {k: int(v, 16) for k, v in h['syms'].items()}
    b = bytearray(bytes.fromhex(h['rom']))
    for sym, new in puts.items():
        name, _, off = sym.partition('+')
        addr = syms[name] + int(off or 0)
        if addr >= PAGE_CODE:
            pg = bytearray(bytes.fromhex(h['page']))
            pg[addr - PAGE_CODE:addr - PAGE_CODE + len(new)] = new
            h['page'] = pg.hex().upper()
        else:
            b[addr - ROM_ORG:addr - ROM_ORG + len(new)] = new
    h['rom'] = b.hex().upper()
    return Patch(prof=prof)


BROKEN = {
    'figures not made': {'neg_fig': b'\x00\x00\x00'},
    'plotter store left on': {'neg_store+1': b'\x12'},
    'commit shows nothing': {'neg_commit': b'\x00\x00\x00'},
    'colour not from the screen': {'neg_col': b'\x3E\x47\x00'},            # LD A,0x47 / NOP: always bright white on black
    'screen clear leaves the sprites on': {'neg_cls': b'\x00\x00\x00\x00'},
    'outline missing (mask surround left see-through)': {'g_add.neg_ol': NO_OUTLINE},
    'see-through filled (a see-through mask bit drawn in paper)': {'gpix.neg_st': b'\xAF'},   # XOR A: mask 0
    'groups never shared (every figure its own sprites: the half overflows)': {'g_add.neg_grp': b'\x00\x00'},
    'later figure\'s see-through pixels wipe the earlier ones in a shared cell': {"gput.neg_keep": b"\x3E\x00\x00"},  # LD A,0
    'open group never closed at the commit': {'neg_flush': b'\x00\x00\x00'},
    'earlier figures in front (sprite 0 on top)': {'neg_dep+3': b'\x01'},
    'copy at 28 MHz over the interrupt line': {'neg_fast': b'\xB7\x00\x00'},  # OR A / NOP NOP: never near
    'interrupt lost in the figure hook not taken': {'neg_rep': b'\x38\x00'},   # JR C,$+2: never taken at the exit
    'interrupt lost in the redraw hook not taken': {'neg_late+1': b'\x20\x00'},   # JR NZ,$+2: never taken at the exit
}


def _broken(patch, what):
    return _with(patch, BROKEN[what])


NEGATIVES = tuple(BROKEN)


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

NEG_FRAMES = 1500               # not-address: frames a negative control replays (the first map redraws come early)


def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=4)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['figures checked'] or not c['commits checked']:
        fails['no figure or commit reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        outcomes = {}
        for nname, q in negative_patches(patch):
            cq = verify(q, r, stop=min(quick or NEG_FRAMES, NEG_FRAMES))[0]
            uq = unit_tests(q, states)
            reached = cq['figures checked'] and cq['commits checked']
            caught = bool({k for k, v in cq.items() if k.endswith('!')} or any(k.endswith('FAIL!') for k in uq))
            outcomes[nname] = caught if reached else None
        runchecks.negatives(runchecks.RUN, outcomes)
        missed = [k for k, v in outcomes.items() if v is not True]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught' % (len(NEGATIVES) - len(missed), len(NEGATIVES)))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    say('Verify    : %s  %d frames, %d figures (%d pixels), %d sprites made, max %d a frame, %d commits, %d half full -> %s' % (
        os.path.basename(r), c['frames'], c['figures checked'], c['figure pixels compared'], c['sprites made'],
        c['max sprites a frame'], c['commits checked'], c['half full'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    say('Colour    : %d figure pixels in non-black cells, %d unlike their own cell (a figure over cells of different colour '
        'takes the most common); %d screen clears, sprites off at each' % (
            c['colour pixels (non-black cells)'], c['colour pixels unlike their own cell (figure spans cells)'], c['clears checked']))
    vis = (c['visible colour cells checked'], c['visible colour cells a converted plot wrote'], c['visible colour cells the original plot wrote'])
    if first:
        visiblecheck.report(runchecks.RUN, VIS_METHOD, vis[0], vis[1], vis[2], '' if vis[2] else VIS_ZERO)
    say('Visible   : method: %s; %d visible colour cells checked; %d still hold a figure colour; the original wrote %d (%s)' % (
        VIS_METHOD, vis[0], vis[1], vis[2], VIS_ZERO if not vis[2] else 'figure-coloured cells'))
    fr = max(1, c['frames'])
    for n in ('figure', 'commit', 'clear'):
        k = c['cost %s calls' % n]
        if k:
            say('Cost      : %-6s %d calls (%.2f a frame, worst %d), %d T a call (worst %d; 3.5 MHz T; the original %d), '
                '%d pattern bytes a call' % (
                    n, k, k / fr, c['cost %s worst calls a frame' % n], c['cost %s T' % n] // k, c['cost %s worst T' % n],
                    c['cost %s orig T' % n] // k, c['cost %s pattern bytes' % n] // k))
    say('Cost      : worst frame, all hooks: %d T' % c['worst frame hook T'])
    say('Copy      : %d at 28 MHz, %d at the caller\'s speed (the interrupt within %d lines)' % (
        c['commit copies at 28 MHz'], c['commit copies at the caller\'s speed (interrupt near)'], GUARD))
    say('Interrupt : %d figure hooks spanned the frame interrupt\'s line with interrupts off; %d took it at their exit '
        '(the caller\'s interrupts on), each checked against the replay\'s place in the frame' % (
            c['figure windows over the interrupt line'], c['figure interrupts taken at the exit']))
    say('            %d redraw hooks spanned it with interrupts off, %d took it at their exit' % (
        c['commit windows over the interrupt line'], c['commit interrupts taken at the exit']))
    return not fails


VIS_METHOD = ('attribute bytes before and after every figure plot, original and hook build, over the colour cells '
              'each figure\'s pixels cover')
VIS_ZERO = ('the plotter 0xCF2D stores pixels only into the 0x5B00 buffer: a figure takes the map cell\'s colour, so no '
            'cell ever holds a figure colour of its own in the original')


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : nether_earth (map figures as sprites made at each figure plot, shown at the copy)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
