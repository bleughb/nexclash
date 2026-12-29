"""Dun Darach (Gargoyle Games, 48K) - engine 'dun_darach': the hero and the street people as hardware sprites.
Facts and design: games/dun_darach.md; hooks: asm/dun_darach_hooks.asm; the game's places: the sites table
docs/sites/dun_darach.json (no game address stands in this module).

The game composes a back buffer (34 bytes a line), copies it to the screen at the start of each cycle, erases the
figures by save-under and draws them again: the hero at a fixed place (mask then graphic), the street people through
a shared plotter (mode 0: masked, save-under, nibble positions, clipped). The build turns every figure store into NOP
(the buffer keeps the scenery); each figure becomes 16 x 16 sprites, solid inside the game's own mask (owner default
2026-12-21): the graphic in the ink (index 1), every pixel the mask clears and the graphic leaves unset in the paper
colour (index 2: the mask surround, the figure outline, on by default), the pixels the mask keeps see-through (index 0).
The hero hook takes the graphic as the ink plane and writes mask OR graphic into a clean scratch buffer; the figure
hook runs the shared plotter's copy (in the hook page, its buffer base and save list moved) into the clean scratch
buffer (the ink plane, saved) and again over the same rectangle filled with 0xFF (mask OR graphic). The sprites are
shown by the hook after the next window copy, later-drawn figures on higher sprite numbers (in front).

The street scrolls in half pixels every frame between the game's own 4-pixel steps (a cycle: 5 frames): after each window
copy the ULA scroll registers put the new picture back by the step, on the street's lines only (Copper), and take the
offset away over the cycle; the street people's sprites glide by their own step. The window copy and the two shift loops
run at 28 MHz. The game's logic, buffer and screen bytes stay the original's. Patch(smooth=False) is the NXC option with
the game's own steps: three data bytes. The checks reckon by themselves (from the original's code) where the street and
each person stood in the cycle before and compare the Copper list and the sprites at every copy and frame interrupt.
"""
import collections
import json
import os
from fractions import Fraction

from . import hwaddr, runchecks, sitetable

T = sitetable.load('dun_darach')
S = T.site

ROM_ORG = 0x386E                # not-address: free bytes of the 48K ROM, alt ROM image 1
ROM_FONT = 0x3D00               # not-address: the ROM's character set, right after its free bytes
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
STATE = 21                      # not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside the hooks
RAM = hwaddr.BANK_SIZE
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
COPY, T1, SCR, SLIST, STAGE = 0x0800, 0x0C00, 0x1000, 0x1BB0, 0x1E00     # not-address: state page offsets
GSAVE = 0x0400                  # not-address: state page offset of the ink plane being made
V_SPD, V_DROP, V_N, V_SHOWN, V_HALF = 0x1F40, 0x1F41, 0x1F42, 0x1F43, 0x1F44   # not-address: state page offsets
V_W, V_H = 0x1F48, 0x1F49     # not-address: state page offsets (the last rectangle's bytes and lines)
PAGE_LEN = 0x1F60               # not-address: the state page's used part
STRIDE, LINES = 34, 80          # not-address: back buffer bytes a line, window lines (screen y 48-127)
TOP = 48                        # not-address: screen line of the buffer's line 0
COLOURS = [0x00, 0x00, 0x00, 0x00]  # RRRGGGBB: 1 the hero, 2 street people: black, the window ink (attr 0x28 in 99% of window cells)
PAPERS = [0x16, 0x16, 0x16, 0x16]   # RRRGGGBB: the mask surround and body before the first window copy (cyan); each copy then
                                    # sets the hero's and street people's paper from the copied window (commit, paper_rgb)
CLASS_NAMES = {1: 'hero', 2: 'street figure'}
ZXCOL = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]   # ink + 8 bright
ATTR, FRAMES_SV = hwaddr.ATTR, hwaddr.FRAMES
VISIBLE_METHOD = ('per figure draw, the window colour cells under its pixels: a cell holds a figure colour when the '
                  'build\'s back buffer (copied to the ULA) holds figure pixels there; per window copy, each figure\'s '
                  'sprite colour against the ink the original shows under its pixels (most common ink when it spans '
                  'cells of different ink; ink = paper = black cells ignored), its paper pixels against the paper there')

LOW_PAGE = ALT_PAGE + 1         # not-address: source page of the alt ROM's 0x0000-0x1FFF
ISR = 0x0038                    # not-address: the ROM's IM 1 handler
STEP, CYCLE, EDGE = 8, 5, 4     # half pixels the street moves a cycle, frames a cycle, pixels hidden at both sides
V_REM0, V_REM, V_PREV, V_EARLY = 0x0BB2, 0x0BB3, 0x0BB4, 0x0BB8     # not-address: state page offsets (asm)
COP_X, COP_H, COP_EDGE = 3, 5, (9, 11)      # bytes of the Copper list: the street's scroll, its half pixel, its ULA clip
STEPS_MENU = 'Original scroll steps'        # the NXC option: Patch(smooth=False)
STEPS_FRAMES = 4000                         # the option's build: frames of the recording its own replay covers
STEPS_WHAT = 'the street moves in the game\'s own 4-pixel steps instead of gliding'

COP_CALL, COP_ENTRY, COP_JUMP = S('local.copier.call'), S('local.copier.entry'), S('local.copier.jump')
HERO_DRAW, HERO_DONE, HERO_NEXT = S('local.hero.draw'), S('local.hero.done'), S('local.hero.next')
FIG_CALL, PLOT = S('local.street.call'), S('local.street.plotter')
LEFT, LEFT_DONE = S('local.scroll.left'), S('local.scroll.left.done')
RIGHT, RIGHT_DONE = S('local.scroll.right'), S('local.scroll.right.done')
FLAGS, VIEW_EW, VIEW_NS = S('local.depth.flags'), S('local.view.ew'), S('local.view.ns')
PLOT_END = PLOT + len(T.expected('local.street.plotter'))
BUF, SLIST_GAME = S('local.window.buffer'), S('local.save.list')
BUF_END = BUF + STRIDE * LINES
STORES = {S('local.hero.store'): 0x77, S('local.street.store0'): 0x77, S('local.street.store1'): 0x12,
          S('local.street.store2'): 0x12}
SITES = {COP_CALL: ('e_commit', 0xCD), HERO_DONE: ('e_hero', 0xC3), FIG_CALL: ('e_fig', 0xCD), COP_JUMP: ('e_cut', 0xC3),
         LEFT: ('e_left', 0xC3), RIGHT: ('e_right', 0xC3)}
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
from .hooklib import CMP        # noqa: E402  all but R (the game reads no R: A1 notes), T, MEMPTR

_JP = {0xC3, 0xC2, 0xCA, 0xD2, 0xDA, 0xE2, 0xEA, 0xF2, 0xFA, 0xCD, 0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC}


def _profile_path():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', 'dun_darach.json')


def load_profile():
    with open(_profile_path()) as f:
        return json.load(f)


def tables():
    """T1 (4 x 256): byte v -> 4-bit pattern byte k (pixels 2k, 2k + 1): 1 where v's bits 7-2k, 6-2k are set."""
    t1 = bytearray(1024)
    for k in range(4):
        for v in range(256):
            t1[k * 256 + v] = (v >> (7 - 2 * k) & 1) << 4 | (v >> (6 - 2 * k) & 1)
    return bytes(t1)


def plotter_copy(mem):
    """The shared plotter (from the game's own bytes) relocated to COPY: its jumps into itself moved, its buffer base
    -> SCR and its save list -> SLIST. Refuses any other 16-bit operand inside the routine."""
    from .simrun import disasm
    code = bytearray(mem[PLOT:PLOT_END])
    moved = {BUF: SCR, SLIST_GAME: SLIST}
    seen = collections.Counter()
    a = PLOT
    while a < PLOT_END:
        n = disasm(mem, a)[1]
        op = mem[a]
        if n == 3 and op in _JP:
            t = mem[a + 1] | mem[a + 2] << 8
            if PLOT <= t < PLOT_END:
                t = t - PLOT + COPY
                code[a + 1 - PLOT:a + 3 - PLOT] = t.to_bytes(2, 'little')
                seen['jump'] += 1
        else:
            for k in range(1, n - 1):
                w = mem[a + k] | mem[a + k + 1] << 8
                if w in moved and (n == 3 and k == 1 or n == 4 and k == 2):
                    code[a + k - PLOT:a + k + 2 - PLOT] = moved[w].to_bytes(2, 'little')
                    seen[w] += 1
                elif PLOT <= w < PLOT_END and n >= 3 and k == n - 2:
                    raise ValueError('plotter copy: operand %04X at %04X points into the routine' % (w, a))
        a += n
    if seen[BUF] != 1 or seen[SLIST_GAME] != 1 or a != PLOT_END:
        raise ValueError('plotter copy: buffer base / save list operand not found once (%s)' % dict(seen))
    return bytes(code)


def _view(mem):
    class View:
        machine = '48K'
        memory = bytes(mem)
    return View


def is_dun_darach(snap):
    try:
        if T.accepts(snap):
            return True
    except Exception:
        pass
    try:
        from .simrun import addr_view
        return not T.check(_view(addr_view(snap)))
    except Exception:
        return False


class Patch:
    name = 'Dun Darach hero and street people -> hardware sprites (altrom + state page; figure stores off)'

    def __init__(self, prof=None, colours=None, page_override=None, papers=None, depth_byte=None, smooth=True):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(page_override or h['page'])
        self.smooth = smooth
        if not smooth:                                  # the option: the page's `smooth` 0, the sprite clip full width
            i = self.syms['smooth']
            self.page_code = self.page_code[:i] + b'\x00' + self.page_code[i + 1:]
        if len(self.page_code) > GSAVE:
            raise ValueError('state page code reaches the ink plane')
        setup = bytearray(bytes.fromhex(h['setup']))
        cols = colours or COLOURS
        paps = papers or PAPERS
        o = self.syms['setup_end'] - SETUP_ORG - 8
        setup[o:o + 8] = bytes(v for pair in zip(cols, paps) for v in pair)
        if depth_byte is not None:                      # NEXTREG 0x15,n: n at +3
            setup[self.syms['neg_depth'] - SETUP_ORG + 3] = depth_byte
        if not smooth:                                  # NEXTREG 0x19,EDGE / NEXTREG 0x19,255-EDGE: the values at +3, +7
            o = self.syms['clip_x'] - SETUP_ORG
            setup[o + 3], setup[o + 7] = 0, 255
        self.colours, self.papers = list(cols), list(paps)
        self.stub_extra = bytes(setup)
        self.setup_call = SETUP_ORG
        self.hook_page_data = b''
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:min(self.regblock + 20 + 95, ROM_FONT)]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        altpage = bytearray(rom[0x2000:RAM])
        altpage[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(altpage)
        low = bytearray(rom[:0x2000])
        if bytes(low[ISR:ISR + 5]) != b'\xF5\xE5\x2A\x78\x5C':         # PUSH AF / PUSH HL / LD HL,(FRAMES)
            raise ValueError("not Sinclair's 48K ROM")
        low[ISR:ISR + 3] = b'\xC3' + self.syms['e_isr'].to_bytes(2, 'little')
        self.altrom_low = (LOW_PAGE, bytes(low))
        self.sites = []
        for a, (sym, op) in SITES.items():
            self.sites.append((a, None, bytes([op]) + self.syms[sym].to_bytes(2, 'little')))
        for a, old in STORES.items():
            self.sites.append((a, bytes([old]), b'\x00'))
        self.extra_banks = {}

    def page_bytes(self, mem):
        page = bytearray(PAGE_LEN)
        page[:len(self.page_code)] = self.page_code
        page[COPY:COPY + PLOT_END - PLOT] = plotter_copy(mem)
        page[T1:T1 + 1024] = tables()
        return bytes(page)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Dun Darach patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        mem = bytes(RAM) + bytes(ram)
        bad = T.check(_view(mem))
        if bad:
            raise ValueError('not the Dun Darach dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.hook_page_data = self.page_bytes(mem)
        for a, old, new in self.sites:
            if old is not None and bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])
        from . import tailplace
        self.tail_info = tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {12: self.page + self.altrom_low[1]}


def build(z80, out, name, say=print, colours=None):
    import hashlib
    from . import z80tonex as zt
    from . import tailplace
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, None, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    bad += check(plain, z80, None, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch(colours=colours)
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    say(tailplace.line(patch.tail_info))
    bad2 = tailplace.boot_check(spr, z80, patch) + tailplace.boot_check(spr, z80, patch, nexload=True)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    steps = os.path.join(out, name + '_steps.nex')
    p3 = Patch(colours=colours, smooth=False)
    zt.convert(z80, steps, None, True, quiet=True, patch=p3, keep_printer_buffer=True)
    bad3 = tailplace.boot_check(steps, z80, p3)
    a, b = open(spr, 'rb').read(), open(steps, 'rb').read()
    diff = sum(x != y for x, y in zip(a, b)) if len(a) == len(b) else -1
    if diff != 3:
        bad3.append('the option changes %d bytes, 3 expected' % diff)
    say('Steps     : %s  %s  boot %s (option "%s": %d bytes)' % (
        os.path.basename(steps), md5(steps), 'OK' if not bad3 else 'MISMATCH %s' % str(bad3[:3])[:200], STEPS_MENU, diff))
    return not bad and not bad2 and not bad3, patch


# ---------------------------------------------------------------------------------------------
# machines: the original and the patched game (alt ROM, sites, the state page at slot 0 when MMU0 = STATE)
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov; writes below the RAM are counted and dropped."""

    def __init__(self, get, psite=None):
        self.get, self.ov, self.romw, self.psite = get, {}, 0, psite or {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvP(_Ov):
    def __init__(self, get, alt, psite, nm, state):
        _Ov.__init__(self, get, psite)
        self.alt, self.nm, self.state = alt, nm, state

    def __getitem__(self, a):
        if a < RAM:
            if a < 0x2000 and self.nm.nr.get(hwaddr.NR_MMU0) == STATE:
                return self.state[a]
            return self.alt[a]
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < 0x2000 and self.nm.nr.get(hwaddr.NR_MMU0) == STATE:
            self.state[a] = v
        else:
            _Ov.__setitem__(self, a, v)


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[:0x2000] = patch.altrom_low[1]
    alt[0x2000:RAM] = patch.page
    return alt


def _nm(speed=0):
    """The Next model, with the first sprite palette's writes kept in nm.pal (index -> RRRGGGBB), the Copper list in
    nm.cop, its mode in nm.cop_mode and the sprite clip window's writes in nm.clip."""
    from .hooklib import NextModel
    from skoolkit.simulator import Simulator
    nm = NextModel(Simulator(bytearray(65536), {}), speed=speed)
    nm.nr[0x50] = 0xFF
    nm.pal, inner, at = {}, nm.nextreg, [0]
    nm.cop, nm.cop_mode, nm.clip, cop_at = bytearray(2048), 0, [], [0]

    def nextreg(reg, v):
        if reg == 0x40:
            at[0] = v
        elif reg == 0x41 and nm.nr.get(0x43, 0) & 0x70 == 0x20:
            nm.pal[at[0]] = v
            if not nm.nr[0x43] & 0x80:
                at[0] = (at[0] + 1) & 255
        elif reg == 0x60:
            nm.cop[cop_at[0]] = v
            cop_at[0] = (cop_at[0] + 1) & 2047
        elif reg == 0x61:
            cop_at[0] = cop_at[0] & 0x700 | v
        elif reg == 0x62:
            cop_at[0] = cop_at[0] & 0xFF | (v & 7) << 8
            nm.cop_mode = v >> 6
        elif reg == 0x19:
            nm.clip.append(v)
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


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def s8(v):
    return v - 256 if v > 127 else v


def s16(v):
    v &= 0xFFFF
    return v - 65536 if v > 32767 else v      # not-address: the sign of a 16-bit count


def _dead(a, top):
    return 0 < (top - a) & 0xFFFF <= 64


def _run(sim, stop, limit=2000000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


class Rig:
    """The patched side of a verify run: the hook state page and the Next (patterns, attributes) persist."""

    def __init__(self, patch, mem):
        from . import simpool
        from .sk import _rw_simulator
        self.patch, self.simpool, self.RW = patch, simpool, _rw_simulator()
        self.alt = _alt(patch)
        self.state = bytearray(8192)
        self.state[:PAGE_LEN] = patch.page_bytes(mem)
        self.psite = {}
        for a, old, new in patch.sites:
            for k, b in enumerate(new):
                self.psite[a + k] = b
        self.nm = _nm()
        self.figs = []                          # (first staged, end, pixels) of each figure since the last copy
        self.cost, self.frame_t, self.frame_b = {}, collections.Counter(), collections.Counter()
        self.pd = 0                             # half pixels the street went left since the last copy
        self.want0, self.k = Fraction(0), CYCLE
        self.glide = {}                         # sprite number -> (its place at rest, half pixels to go at the copy)
        self.fresh = []                         # (first, end, half pixels) of the figures drawn since the last copy
        self.last, self.now_at = {}, {}         # record -> its place on the screen in the last cycle, in this one
        self.was, self.kept = None, False       # the figures of the last copy after an area change; this copy keeps them
        self._setup(mem)

    def shift(self):
        """Half pixels the Copper list moves the street to the right."""
        return -(2 * s8(self.nm.cop[COP_X]) + (self.nm.cop[COP_H] >> 2 & 1))

    def figure(self, get, R, n0, n1):
        """A street figure drawn: how far its place on the screen moved since the last cycle (else: with the street)."""
        ix = R[8] << 8 | R[9]
        w = lambda a: get(a) | get(a + 1) << 8
        f = get(FLAGS)
        a, b = (w(ix + 5), w(VIEW_EW)) if f & 1 else (w(ix + 7), w(VIEW_NS))
        at, old = s16(b - a) if f & 2 else s16(a - b), self.last.get(ix)
        self.now_at[ix] = at
        self.fresh.append((n0, n1, self.pd if old is None or abs(old - at) > 2 else 8 * (old - at)))

    def offsets(self, fl, c):
        """The offsets of this moment: the street's within half a half pixel of the straight line and 0 at the end,
        every gliding sprite's the same way in whole pixels. The option's build: none at any time, the Copper off."""
        if not self.patch.smooth:
            if self.shift() or self.nm.cop_mode:
                fl.append('the street has an offset in the build with the game\'s own steps')
            c['copies and interrupts with no offset'] += 1
        else:
            left, got = self.want0 * (CYCLE - self.k) / CYCLE, self.shift()
            if abs(got - left) > Fraction(1, 2) or (self.k == CYCLE and got):
                fl.append('street %d half pixels off its place, %s expected' % (got, float(left)))
            c['street offset %d' % got] += 1
        for n, (x, g) in self.glide.items():
            a = self.nm.attrs[n]
            d = a[0] + 256 * (a[2] & 1) - x
            want = Fraction(g * (CYCLE - self.k), CYCLE * 2)
            if abs(d - want) > Fraction(3, 4) or (self.k == CYCLE and d):
                fl.append('sprite %d: %d pixels off its place, %s expected' % (n, d, float(want)))
            c['people offsets checked'] += 1

    def commit(self, cut, before, fl, c):
        """A window copy: the new offsets. before: the half pixels shown in the frame before, set for this one."""
        smooth = self.patch.smooth
        if self.kept:                           # the same buffer again after an area change: nothing new, all at rest
            c['copies that keep an area change\'s figures'] += 1
            self.offsets(fl, c)
            return
        early = self.state[V_EARLY]
        self.last = {} if cut else self.now_at
        if cut or not smooth:
            self.want0, self.k = Fraction(0), early
        else:
            carried = before[0 if early else 1]
            self.want0, self.k = Fraction(self.pd + carried), early
            c['copies %s' % ('before the street is drawn' if early else 'after it was drawn')] += 1
            c['copies with an offset carried on'] += bool(carried)
        if smooth and s8(self.state[V_REM0]) != self.want0:
            fl.append('half pixels to go %d, %s expected' % (s8(self.state[V_REM0]), self.want0))
        self.glide = {}
        for n0, n1, g in self.fresh:
            for n in range(n0, n1):
                e = self.state[STAGE + 5 * n:STAGE + 5 * n + 5]
                self.glide[n] = (e[0] + 256 * (e[2] & 1), 0 if cut or not smooth else g)
        self.now_at, self.pd, self.fresh = {}, 0, []
        if smooth and self.nm.cop_mode != 3:
            fl.append('the Copper is off')
        if early:
            self.offsets(fl, c)

    def rest(self):
        """The gliding sprites at their places at rest, for the comparison with the copied screen."""
        for n, (x, g) in self.glide.items():
            a = self.nm.attrs[n]
            a[0], a[2] = x & 255, a[2] & 0xFE | x >> 8

    def _setup(self, mem):
        m = bytearray(mem)
        m[SETUP_ORG:SETUP_ORG + len(self.patch.stub_extra)] = self.patch.stub_extra
        sim = self.RW(m, {})
        _bind(self.nm, sim)
        hl_call(sim, SETUP_ORG)
        self.nm.events[:] = []                  # the start-up's sprite hiding is not a commit

    def run(self, get, regs, pc, stop, speed=None):
        p = _OvP(get, self.alt, self.psite, self.nm, self.state)
        sim = self.simpool.machine(self.RW, p, list(regs), slot='p')
        if speed is not None:
            self.nm.nr[7] = speed
        _bind(self.nm, sim)
        sim.registers[24] = pc
        t0 = self.nm.now()
        ok = _run(sim, stop)
        self.last_t = self.nm.now() - t0
        return ok, p, sim


def hl_call(sim, addr, sp=0xFFF0):     # not-address: the verifier's own stack for the start-up run
    R, m = sim.registers, sim.memory
    R[12] = sp
    m[sp], m[sp + 1] = 0x00, 0x00
    R[24] = addr
    _run(sim, 0)


def _orig(get, regs, pc, stop):
    from . import simpool
    from skoolkit.simulator import Simulator
    o = _Ov(get)
    sim = simpool.machine(Simulator, o, list(regs), slot='o')
    sim.set_tracer(_NoPorts())
    sim.registers[24] = pc
    ok = _run(sim, stop)
    return ok, o, sim


def staged(state, n0, n1, nm):
    """Screen pixels {(x, y): index} of staged sprites n0..n1-1 (their patterns from the Next's pattern RAM), later
    ones over earlier ones."""
    px = {}
    for i in range(n0, n1):
        e = state[STAGE + 5 * i:STAGE + 5 * i + 5]
        px.update(sprite_pixels(e, nm))
    return px


def sprite_pixels(e, nm):
    """{(x, y): 4-bit index} of one sprite's non-transparent pixels (index 0 see-through: NEXTREG 0x4B = 0)."""
    x = e[0] | (e[2] & 1) << 8
    y = e[1] | (e[4] & 1) << 8
    n = (e[3] & 63) << 1 | (e[4] >> 6 & 1)
    pat = nm.pattern[n * 128:n * 128 + 128]
    out = {}
    for r in range(16):
        for c in range(16):
            b = pat[r * 8 + c // 2]
            v = b >> 4 if c % 2 == 0 else b & 15
            if v != nm.nr.get(0x4B, 0xE3) & 15:
                out[(x - 32 + c, y - 32 + r)] = v
    return out


def shown_pixels(nm):
    """The shown sprites composed as the Next does: sprite 127 on top unless NEXTREG 0x15 bit 6 puts sprite 0 on top."""
    out = {}
    order = list(nm.attrs)
    if nm.nr.get(0x15, 0) & 0x40:
        order.reverse()
    for a in order:
        if a[3] & 0x80:
            out.update(sprite_pixels(a, nm))
    return out


def planes(get, R, pc, stop):
    """The figure the original draws at this event, from its own code: the original run again with the buffer read as
    0 (the graphic: the ink plane) and as 0xFF (mask OR graphic: 0 where the paper shows) -> {(x, y): 1 ink, 2 paper}
    on the screen (x < 256)."""
    out = {}
    runs = []
    for fill in (0, 0xFF):
        g = (lambda a, fill=fill: fill if BUF <= a < BUF_END else get(a))
        runs.append(_orig(g, R, pc, stop)[1])
    o0, of = runs
    for a in range(BUF, BUF_END):
        col = (a - BUF) % STRIDE
        if col >= 32:
            continue
        ink, keep = o0[a], of[a]
        if ink == 0 and keep == 0xFF:
            continue
        y, x0 = TOP + (a - BUF) // STRIDE, col * 8
        for k in range(8):
            if ink >> (7 - k) & 1:
                out[(x0 + k, y)] = 1
            elif not keep >> (7 - k) & 1:
                out[(x0 + k, y)] = 2
    return out


def _bit(get, x, y):
    a = BUF + (y - TOP) * STRIDE + x // 8
    return get(a) >> (7 - x % 8) & 1


# ---------------------------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------------------------

class _Abort(Exception):
    pass


def visible_cells(o, p, get, c):
    """Visible colour cells of one figure draw: the window cells (8 x 8 on the screen) where the original's buffer
    gained figure pixels; 'figure' when the build's buffer holds figure pixels there too (they would take the cell's
    colour on the ULA), 'original' for the original's."""
    cells = collections.defaultdict(lambda: [0, 0])
    for a in range(BUF, BUF_END):
        b0 = get(a)
        col = (a - BUF) % STRIDE
        if col >= 32:
            continue
        key = ((TOP + (a - BUF) // STRIDE) >> 3, col)
        if o[a] & ~b0 & 255:
            cells[key][0] = 1
        if p[a] & ~b0 & 255:
            cells[key][1] = 1
    for orig, built in cells.values():
        if orig or built:
            c['visible cells checked'] += 1
            c['visible cells original'] += orig
            c['visible cells figure'] += built


def colour_check(rig, o, c):
    """Per window copy: each figure's sprites carry the colours the original shows its pixels in at that moment (the
    attribute cells after the original's copy): the ink of the cells under its ink pixels and the paper of the cells
    under its paper pixels (the mask surround and body), the most common one when they differ; cells with
    ink = paper = black are left out (counted: there the original shows the figure not at all)."""
    fl = []
    for n0, n1, px in rig.figs:
        for idx, what, key in ((1, 'colour', lambda a: (a & 7) | (a >> 3 & 8)),
                               (2, 'paper colour', lambda a: (a >> 3 & 7) | (a >> 3 & 8))):
            cnt = collections.Counter()
            black = 0
            for (x, y), v in px.items():
                if v == idx and 0 <= x < 256 and 0 <= y < 192:
                    a = o[ATTR + (y >> 3) * 32 + (x >> 3)]
                    if a & 0x3F:
                        cnt[key(a)] += 1
                    else:
                        black += 1
            if black:
                c['%s moments with pixels in black cells' % what] += 1
            if not cnt or n1 <= n0:
                c['%s moments with no coloured cell' % what] += 1
                continue
            top = cnt.most_common(2)
            if len(top) > 1:
                c['%s moments spanning cells' % what] += 1
                if top[0][1] == top[1][1]:
                    c['%s moments tied' % what] += 1
            want = ZXCOL[top[0][0]]
            got = {rig.nm.pal.get((rig.state[STAGE + 5 * i + 2] >> 4) * 16 + idx) for i in range(n0, n1)}
            c['%s moments checked' % what] += 1
            c['%s %02X moments' % (what, want)] += 1
            if got != {want}:
                fl.append('sprite %s %s, the original shows %02X' % (what, sorted('%02X' % g if g is not None else '-' for g in got), want))
    return fl


def cost(rig, c, kind, extra, n0):
    """Pace and blitter numbers: the hook's own time a call (patched minus original, 3.5 MHz T), its block bytes
    (scratch copy, 128-byte 4-bit pattern uploads, sprite attributes), per frame."""
    f = c['frames']
    n = rig.state[V_N] - n0 if kind != 'commit' else 0
    if kind == 'hero':
        blk = rig.state[V_W] * rig.state[V_H] + 128 * n
    elif kind == 'figure':
        blk = 128 * n
    elif kind == 'commit':
        blk = 5 * rig.state[V_SHOWN]
    else:
        blk = 0
    st = rig.cost.setdefault(kind, {'calls': 0, 'T': 0.0, 'worst T': 0.0, 'bytes': 0, 'frames': collections.Counter()})
    st['calls'] += 1
    st['T'] += extra
    st['worst T'] = max(st['worst T'], extra)
    st['bytes'] += blk
    st['frames'][f] += 1
    rig.frame_t[f] += extra
    rig.frame_b[f] += blk


def event(rig, pc, get, R, c, ex, pend, kind, speed=None):
    """One hook event from the live state: original and patched to the meeting point, compared."""
    if kind == 'scroll':
        stop = LEFT_DONE if pc == LEFT else RIGHT_DONE
    elif kind == 'interrupt':
        stop = get(R[12]) | get((R[12] + 1) & 0xFFFF) << 8
    else:
        stop = {FIG_CALL: FIG_CALL + 3, HERO_DRAW: HERO_NEXT, HERO_DONE: HERO_NEXT, COP_CALL: COP_CALL + 3}.get(pc)
    if pc == COP_JUMP:                          # a tail jump: the meeting point is the return address on the stack
        stop = get(R[12]) | get((R[12] + 1) & 0xFFFF) << 8
    n0 = rig.state[V_N]
    if kind == 'commit':
        rig.kept = bool(rig.was) and not pend and pc == COP_CALL
        if rig.kept:                            # the original's buffer still holds the figures of the area change
            pend.update(rig.was)
        rig.was = dict(pend) if pc == COP_JUMP else None
    before, ev0 = (s8(rig.state[V_PREV]), s8(rig.state[V_REM])), len(rig.nm.events)
    ok1, o, so = _orig(get, R, pc, stop)
    ok2, p, sp = rig.run(get, R, pc, stop, speed)
    cost(rig, c, kind, rig.last_t - (so.registers[25] - R[25]), n0)
    fl = []
    if not ok1 or not ok2:
        fl.append('no return (%s %s)' % (ok1, ok2))
    ro, rp = so.registers, sp.registers
    for i in CMP:
        if ro[i] != rp[i]:
            fl.append('register %d %02X/%02X' % (i, ro[i], rp[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    top = ro[12]
    for a in set(o.ov) | set(p.ov):
        if o[a] == p[a] or _dead(a, top):
            continue
        if BUF <= a < BUF_END and kind in ('figure', 'hero'):
            continue
        fl.append('memory %04X %02X/%02X' % (a, o[a], p[a]))
        if len(fl) > 8:
            break
    if kind in ('figure', 'hero'):
        n1 = rig.state[V_N]
        sp_px = staged(rig.state, n0, n1, rig.nm)
        for a in range(BUF, BUF_END):
            if p[a] != get(a):
                fl.append('buffer written %04X' % a)
                break
        want = planes(get, R, pc, stop)
        got = {k: v for k, v in sp_px.items() if k[0] < 256}
        ink = sum(1 for v in want.values() if v == 1)
        missing = sum(1 for k, v in want.items() if v == 1 and got.get(k) != 1)
        surround = sum(1 for k, v in want.items() if v == 2 and got.get(k) != 2)
        extra = sum(1 for k in got if k not in want)
        if missing:
            fl.append('figure pixels missing %d of %d' % (missing, ink))
        if surround:
            fl.append('mask surround (outline, solid body) pixels missing %d of %d' % (surround, len(want) - ink))
        if extra:
            fl.append('sprite pixels not in the figure or its mask %d' % extra)
        if want and not got:
            c['figures with no sprite'] += 1
        visible_cells(o, p, get, c)
        c['figure pixels compared'] += ink
        c['mask pixels'] += len(want) - ink
        c[kind + 's checked'] += 1
        pend.update(sp_px)
        rig.figs.append((n0, n1, sp_px))
        if kind == 'figure':
            rig.figure(get, R, n0, n1)
        else:
            rig.fresh.append((n0, n1, 0))       # the hero stands still on the screen
        c['max staged'] = max(c['max staged'], n1)
        c['max figure bytes a line'] = max(c['max figure bytes a line'], rig.state[V_W])
    elif kind == 'commit':
        if not rig.nm.burst_ok(ev0):
            fl.append('attributes not in one burst')
        rig.commit(pc == COP_JUMP, before, fl, c)
        rig.rest()
        vis = shown_pixels(rig.nm)
        if vis != pend:
            fl.append('shown sprites differ: %d shown, %d expected' % (len(vis), len(pend)))
        bad = 0
        for (x, y), v in vis.items():
            if 0 <= x < 256 and TOP <= y < TOP + LINES:
                if (v == 1) != bool(_bit(get, x, y)):
                    bad += 1
                c['shown pixels compared'] += 1
        if bad:
            fl.append('shown sprite pixels differ from the copied screen %d (depth or colour plane)' % bad)
        fl += colour_check(rig, o, c)
        rig.figs = []
        rig.nm.events[:] = []
        c['commits checked'] += 1
        if pc == COP_JUMP:
            c['area-change commits checked'] += 1
        c['max sprites shown'] = max(c['max sprites shown'], rig.state[V_SHOWN])
        pend.clear()
    elif kind == 'scroll':
        rig.pd += STEP if pc == LEFT else -STEP
        c['scroll steps checked'] += 1
    elif kind == 'interrupt':
        rig.k = min(rig.k + 1, CYCLE)
        rig.offsets(fl, c)
        c['interrupts checked'] += 1
    else:
        c[kind + ' checked'] += 1
    if rig.nm.c.get('upload into a shown pattern!'):
        fl.append('upload into a shown pattern')
        rig.nm.c['upload into a shown pattern!'] = 0
    if fl:
        k = '%s mismatch!' % kind
        c[k] += 1
        if len(ex[k]) < 5:
            ex[k].append((c['frames'], hex(pc), fl[:6]))
    return not fl


def verify(patch, rzx_path, stop=None, collect=0, progress=None, abort=False):
    from .simrun import play_rzx
    c, ex = collections.Counter(), collections.defaultdict(list)
    states = collections.defaultdict(list)
    st = {'sim': None, 'rig': None, 'span': False}
    pend = {}
    kinds = {FIG_CALL: 'figure', HERO_DRAW: 'hero', HERO_DONE: 'no-hero', COP_CALL: 'commit', COP_JUMP: 'commit',
             LEFT: 'scroll', RIGHT: 'scroll', ISR: 'interrupt'}

    class H:
        def on_sim(self, sim):
            st['sim'] = sim

        def on_frame(self, n):
            c['frames'] = n
            if progress and n % 500 == 0:
                progress(n)

        def on_desync(self, f, e):
            c['desync at frame %d!' % f] += 1

        def before(self, pc):
            if pc not in kinds:
                return
            sim = st['sim']
            m = sim.memory
            if st['rig'] is None:
                rig = st['rig'] = Rig(patch, bytes(m[a] for a in range(65536)))
                edge = [rig.nm.cop[i] for i in COP_EDGE]
                if edge != [EDGE, 255 - EDGE] or rig.nm.clip != (edge if patch.smooth else [0, 255]) + [0, 191]:
                    c['the street and the sprites are not clipped alike!'] += 1
            kind = kinds[pc]
            if pc == HERO_DRAW:
                st['span'] = True
            elif pc == HERO_DONE:
                if st['span']:
                    st['span'] = False
                    return
            get = m.__getitem__
            R = list(sim.registers)
            ok = event(st['rig'], pc, get, R, c, ex, pend, kind)
            if collect and len(states[kind]) < collect:
                states[kind].append((pc, R, bytes(m[a] for a in range(65536))))
            if not ok and abort:
                raise _Abort()
    try:
        play_rzx(rzx_path, H(), stop=stop)
    except _Abort:
        c['aborted at first failure'] += 1
    if st['rig'] is not None:
        c['drops'] = st['rig'].state[V_DROP]
        verify.cost = pace_lines(st['rig'], c['frames'])
    return c, ex, states


def pace_lines(rig, frames):
    """The B2 pace and blitter numbers from the replay's hook events."""
    out = []
    for kind, st in sorted(rig.cost.items()):
        n = st['calls']
        out.append('%s: %.2f calls a frame (worst %d), %.0f T a call (worst %.0f), %.0f block bytes a call' % (
            kind, n / max(frames, 1), max(st['frames'].values()), st['T'] / n, st['worst T'], st['bytes'] / n))
    if rig.frame_t:
        wf = max(rig.frame_t, key=rig.frame_t.get)
        out.append('worst frame %d: %.0f T in hooks, %d block bytes; mean %.0f T, %.0f bytes a frame' % (
            wf, rig.frame_t[wf], rig.frame_b[wf], sum(rig.frame_t.values()) / max(frames, 1),
            sum(rig.frame_b.values()) / max(frames, 1)))
    return out


def unit_tests(patch, states, neg=None):
    """Every collected event again at the four incoming clocks, from a fresh hook state each: the same result,
    the caller's speed back."""
    u = collections.Counter()
    cases = []
    states = {k: v for k, v in states.items() if k != 'interrupt'}
    for kind, lst in states.items():
        for pc, R, mem in lst:
            cases.append((kind, pc, R, mem))
            if kind == 'figure':                # the record's x one nibble on: the shifted path (EX AF,AF', EXX)
                m = bytearray(mem)
                ix = R[8] << 8 | R[9]
                for o in (5, 7):
                    w = (m[ix + o] | m[ix + o + 1] << 8) + 1
                    m[ix + o], m[ix + o + 1] = w & 255, w >> 8 & 255
                cases.append(('figure shifted', pc, R, bytes(m)))
    for kind, pc, R, mem in cases:
        if True:
            for speed in (0, 1, 2, 3):
                rig = Rig(patch, mem)
                c, ex = collections.Counter(), collections.defaultdict(list)
                get = mem.__getitem__
                pend = {}
                if kind == 'commit':
                    continue
                ok = event(rig, pc, get, R, c, ex, pend, kind.split()[0], speed)
                if rig.nm.nr.get(7, 0) & 3 != speed:
                    ok = False
                u['%s speed %d %s' % (kind, speed, 'ok' if ok else 'FAIL!')] += 1
    return u


def _steps(sim, stop, inject=None, limit=2000000):
    """_run, with one IM 1 interrupt accepted before the first instruction inject(sim) is true for (IFF on):
    PC pushed, PC = 0x0038, interrupts off. -> (returned, interrupt taken)."""
    from skoolkit.simutils import IFF, PC, SP
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n, took = 0, False
    while R[PC] != stop:
        if inject and not took and R[IFF] and inject(sim):
            sp = (R[SP] - 2) & 0xFFFF
            mem[sp], mem[(sp + 1) & 0xFFFF] = R[PC] & 255, R[PC] >> 8
            R[SP], R[PC], R[IFF], took = sp, 0x0038, 0, True
        ops[mem[R[PC]]]()
        n += 1
        if n > limit:
            return False, took
    return True, took


def irq_tests(patch, states):
    """A frame interrupt arriving inside a hook (state page in, interrupts on): the build defers it (isr at the page's
    0x0038, the ROM handler at LEAVE) and must end where the original ends with the same interrupt taken at the
    event's start: registers, memory (FRAMES and the keyboard state included), interrupts on again."""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import IFF
    u = collections.Counter()
    for kind, lst in states.items():
        for pc, R, mem in lst[:2]:
            if kind not in ('figure', 'hero') or not R[IFF]:
                continue
            stop = {FIG_CALL: FIG_CALL + 3, HERO_DRAW: HERO_NEXT}[pc]
            get = mem.__getitem__
            o = _Ov(get)
            from . import simpool
            so = simpool.machine(Simulator, o, list(R), slot='o')
            so.set_tracer(_NoPorts())
            so.registers[24] = pc
            ok1, t1 = _steps(so, stop, lambda s: True)
            for nth in (1, 40):
                rig = Rig(patch, mem)
                p = _OvP(get, rig.alt, rig.psite, rig.nm, rig.state)
                sp = rig.simpool.machine(rig.RW, p, list(R), slot='p')
                _bind(rig.nm, sp)
                sp.registers[24] = pc
                seen = [0]

                def inside(s, nth=nth, seen=seen, nm=rig.nm):
                    if s.registers[24] < 0x2000 and nm.nr.get(hwaddr.NR_MMU0) == STATE and s.registers[24] >= 0x40:
                        seen[0] += 1
                        return seen[0] >= nth
                    return False
                ok2, t2 = _steps(sp, stop, inside)
                fl = []
                if not (ok1 and ok2 and t1 and t2):
                    fl.append('no return or no interrupt (%s %s %s %s)' % (ok1, ok2, t1, t2))
                for i in CMP:
                    if so.registers[i] != sp.registers[i]:
                        fl.append('register %d' % i)
                top = so.registers[12]
                for a in set(o.ov) | set(p.ov):
                    if o[a] != p[a] and not _dead(a, top) and not (BUF <= a < BUF_END):
                        fl.append('memory %04X' % a)
                        break
                f0 = mem[FRAMES_SV] | mem[FRAMES_SV + 1] << 8
                if (p[FRAMES_SV] | p[FRAMES_SV + 1] << 8) != (f0 + 1) & 0xFFFF:
                    fl.append('FRAMES not counted')
                u['interrupt in %s (instruction %d) %s' % (kind, nth, 'ok' if not fl else 'FAIL!')] += 1
                if fl:
                    u['interrupt detail: %s' % '; '.join(fl[:3])] += 1
    return u


def _broken(patch, what):
    import copy
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    syms = {k: int(v, 16) for k, v in h['syms'].items()}

    def put(addr, new):
        b = bytearray(bytes.fromhex(h['rom']))
        b[addr - ROM_ORG:addr - ROM_ORG + len(new)] = new
        h['rom'] = b.hex().upper()
    page = None
    if what == 'hero not made':
        put(syms['neg_hero'], b'\x00\x00\x00')
    elif what == 'figures not made':
        put(syms['neg_fig'], b'\x00\x00\x00')
    elif what == 'commit shows nothing':
        put(syms['neg_commit'], b'\x00\x00\x00')
    elif what == 'scratch not cleared':
        q = bytearray(bytes.fromhex(h['page']))
        i = syms['neg_clear']                           # tile: LD A,(HL) / LD (HL),0
        assert q[i:i + 3] == bytes([0x7E, 0x36, 0x00])
        q[i + 1:i + 3] = b'\x00\x00'
        page = q.hex()
    elif what == 'outline missing, body see-through':   # the paper plane dropped: graphic only (the old see-through build)
        q = bytearray(bytes.fromhex(h['page']))
        for k in ('neg_paper1', 'neg_paper2'):
            assert q[syms[k]] == 0x2F                   # CPL -> XOR A
            q[syms[k]] = 0xAF
        page = q.hex()
    elif what == 'hero mask ignored':                   # hero: mask OR graphic -> graphic only (a paper box)
        q = bytearray(bytes.fromhex(h['page']))
        i = syms['neg_mask']
        assert q[i:i + 3] == bytes([0xDD, 0x7E, 0x00])  # LD A,(IX+0) -> XOR A / NOP / NOP
        q[i:i + 3] = b'\xAF\x00\x00'
        page = q.hex()
    elif what == 'street figure mask not drawn':        # no 0xFF fill: the second run gives the graphic only
        q = bytearray(bytes.fromhex(h['page']))
        i = syms['neg_fill']
        assert q[i:i + 2] == bytes([0x36, 0xFF])        # LD (HL),0xFF -> NOP / NOP
        q[i:i + 2] = b'\x00\x00'
        page = q.hex()
    elif what == 'interrupt not deferred':
        q = bytearray(bytes.fromhex(h['page']))
        q[syms['neg_isr']:syms['neg_isr'] + 3] = b'\x00\x00\x00'        # isr: LD (V_PEND),A -> NOPs
        page = q.hex()
    elif what.startswith('figures gone after an area change'):   # version 1.0: the loop's next copy hides them for a cycle
        q = bytearray(bytes.fromhex(h['page']))
        i = syms['commit'] + 3                          # LD HL,V_WAS / LD A,(HL) -> XOR A
        assert q[i:i + 3] == bytes([0x7E, 0x36, 0x00])
        q[i] = 0xAF
        page = q.hex()
    elif what in SMOOTH_FAULTS:
        k, d, old, new = SMOOTH_FAULTS[what]
        i = syms[k] + d
        b = bytes.fromhex(h['rom'])[i - ROM_ORG:]
        i += b.index(old)
        assert i <= syms[k] + d + 64
        put(i, new)
    cols, paps, depth = patch.colours, patch.papers, None
    if what == 'wrong colour':
        cols = [c ^ 0x02 for c in cols]                                 # every class one blue step off
    if what == 'wrong paper colour':                    # the window paper table one blue step off
        q = bytearray(bytes.fromhex(page or h['page']))
        i = syms['paper_rgb']
        q[i:i + 16] = bytes(v ^ 0x02 for v in q[i:i + 16])
        page = q.hex()
    if what == 'depth reversed':
        depth = 0x41                                                    # NEXTREG 0x15: sprite 0 on top
    p = Patch(prof=prof, colours=cols, page_override=page, papers=paps, depth_byte=depth, smooth=what not in STEPS_FAULTS)      # the two faults of the option's build
    if what == 'paper index see-through':               # NEXTREG 0x4B,2: the paper pixels see-through, index 0 shown
        st = bytearray(p.stub_extra)
        i = st.find(bytes([0xED, 0x91, 0x4B, 0x00]))
        st[i + 3] = 2
        p.stub_extra = bytes(st)
    if what == 'street stores left on':
        p.sites = [s for s in p.sites if s[0] not in (S('local.street.store0'), S('local.street.store1'), S('local.street.store2'))]
    if what == 'area-change commit left out':
        p.sites = [s for s in p.sites if s[0] != COP_JUMP]
    if what == 'hero store left on':
        p.sites = [s for s in p.sites if s[0] != S('local.hero.store')]
    if what == "the option's street still glides":
        i = p.syms['smooth']
        p.page_code = p.page_code[:i] + b'\x01' + p.page_code[i + 1:]
    return p


# the glide's planted faults in the ROM code: symbol, offset, the bytes found there, what replaces them
SMOOTH_FAULTS = {
    'offset to the wrong side': ('neg_sign', 0, b'\xED\x44', b'\x00\x00'),                 # NEG -> nothing
    'half pixel left out': ('neg_half', 0, b'\xED\x92\x60', b'\xED\x92\x7F'),              # NEXTREG 0x60 -> 0x7F
    'people glide with the street, not by their own step': ('neg_own', 0, b'\x32', b'\x3A'),   # LD (V_G),A -> LD A,(V_G)
    'no step at the interrupt': ('neg_tick', 0, b'\xC4', b'\x00\x00\x00'),                     # CALL NZ,tick -> nothing
    'the shift not counted': ('neg_pend', 0, b'\x86\x77', b'\x00\x00'),                      # ADD A,(HL) / LD (HL),A
    'the shift loop a byte short': ('e_left', 0, bytes([0x06, 170]), bytes([0x06, 169]))}
STEPS_FAULTS = ("the option's street still glides", 'figures gone after an area change (option)')
NEGATIVES = ('hero not made', 'figures not made', 'commit shows nothing', 'scratch not cleared',
             'street stores left on', 'hero store left on', 'interrupt not deferred', 'wrong colour',
             'area-change commit left out', 'outline missing, body see-through', 'paper index see-through',
             'hero mask ignored', 'street figure mask not drawn', 'wrong paper colour', 'depth reversed',
             'figures gone after an area change', *SMOOTH_FAULTS, *STEPS_FAULTS)


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def _verify_steps(patch, r, quick, say):
    """The option's build (the game's own steps) over the recording's start: the same checks, no offset at any time."""
    c, ex, _ = verify(Patch(prof=patch.prof, smooth=False), r, stop=min(quick or STEPS_FRAMES, STEPS_FRAMES))
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['commits checked'] or not c['scroll steps checked'] or not c['copies and interrupts with no offset']:
        fails['nothing verified'] = 1
    say('Option    : "%s": %d frames, %d window copies (%d after an area change), %d copies and interrupts with no offset -> %s' % (
        STEPS_MENU, c['frames'], c['commits checked'], c['area-change commits checked'],
        c['copies and interrupts with no offset'], 'IDENTICAL' if not fails else 'FAILED %s %s' % (fails, str(dict(ex))[:400])))
    return not fails


def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=4)
    pace = list(getattr(verify, 'cost', []))         # before the negative controls' replays replace it
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['figures checked'] or not c['heros checked'] or not c['commits checked']:
        fails['a figure, hero or commit never reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    u.update(irq_tests(patch, states))
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if not any(k.startswith('interrupt in') for k in u):
        fails['no deferred-interrupt case ran'] = 1
    if quick is None or quick > 3000:
        if not c['area-change commits checked']:
            fails['no area-change commit reached'] = 1
        if not c["copies that keep an area change's figures"]:
            fails['no copy right after an area change reached'] = 1
    for k in ('scroll steps checked', 'interrupts checked', 'people offsets checked', 'copies with an offset carried on'):
        if not c[k]:
            fails['none: ' + k] = 1
    if not c['colour moments checked']:
        fails['no figure colour checked'] = 1
    missed, outcome = [], {}
    if first:
        for nname, q in negative_patches(patch):
            uq = unit_tests(q, states)
            uq.update(irq_tests(q, states))
            caught = any(k.endswith('FAIL!') for k in uq)
            if not caught:                      # the replay only when the unit cases do not catch it
                cq = verify(q, r, stop=quick, abort=True)[0]
                caught = bool({k for k, v in cq.items() if k.endswith('!') and 'desync' not in k})
            outcome[nname] = caught
            if not caught:
                missed.append(nname)
        runchecks.negatives(runchecks.RUN, outcome)
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught' % (len(NEGATIVES) - len(missed), len(NEGATIVES)))
        from . import visiblecheck
        e = visiblecheck.report(runchecks.RUN, VISIBLE_METHOD, c['visible cells checked'], c['visible cells figure'],
                                c['visible cells original'])
        say('Visible   : %s; %d cells checked, %d still holding a figure colour, %d in the original -> %s' % (
            VISIBLE_METHOD[:60] + '...', c['visible cells checked'], c['visible cells figure'], c['visible cells original'],
            (e or {}).get('status', '?') if isinstance(e, dict) else e))
        if c['visible cells figure'] or not c['visible cells checked'] or not c['visible cells original']:
            fails['visible colour cells'] = 1
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    say('Verify    : %s  %d frames, %d street figures, %d heroes, %d no-hero, %d figure pixels (%d mask), %d commits, '
        '%d after an area change, max %d sprites, %d left out -> %s' % (
            os.path.basename(r), c['frames'], c['figures checked'], c['heros checked'], c['no-hero checked'],
            c['figure pixels compared'], c['mask pixels'], c['commits checked'], c['area-change commits checked'],
            c['max sprites shown'], c['drops'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
    say('Street    : %d scroll steps, %d interrupts; %s' % (c['scroll steps checked'], c['interrupts checked'], ', '.join(
        '%s %d' % (k, v) for k, v in sorted(c.items()) if 'offset' in k or k.startswith('copies'))))
    say('Colour    : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(c.items()) if k.startswith(('colour', 'paper colour'))))
    for line in pace:
        say('Pace      : %s' % line)
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:300]))
    if first:
        return _verify_steps(patch, r, quick, say) and not fails
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : dun_darach (hero and street people as sprites, the street scrolled in half pixels every frame)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {STEPS_MENU: {
        'logic': False, 'what': STEPS_WHAT, 'default': name + '_steps.nex', 'loading': None, 'colours': {}}}}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    rz = list(a.rzx or [])
    if not rz:                                  # a rebuild (records, mkrecord): the build and its boot checks only
        say('Verify    : no recording: build only, nothing verified')
    for i, r in enumerate(rz):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
