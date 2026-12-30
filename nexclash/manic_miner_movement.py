"""Manic Miner's "Enhanced movement": the engine manic_miner with its hooks' SMOOTH form (asm/manic_miner_hooks.asm).
Idea: Jason Godwin's manic-miner-smooth for the 48K Spectrum (MIT; permission given 2026-12-29; games/manic_miner.md).

The game takes a step every 4.3 to 4.8 frames and every figure jumps 2 pixels across, up to 4 up or down. Here the plots note
their figures, and at the step's picture copy the copper gets a list that takes every sprite from its last place to its new
one a pixel at a time, always at line 250, below the play area. The game itself runs as before: same steps, same pace.

`nexclash.py auto` builds it (NAME_movement.nex, the option MENU over the sprite build) and with recordings proves it (run, below). Alone:

    python -m nexclash.manic_miner_movement build GAME.z80 -o OUT.nex
    python -m nexclash.manic_miner_movement cases                     the hooks alone: every way, every line the beam may be on; the builds
                                                                      broken on purpose
    python -m nexclash.manic_miner_movement check GAME.z80 RECORDING.rzx ..      the whole game beside the original and beside the build
                                                                      without it, on the recording's inputs
"""
import argparse
import collections
import concurrent.futures
import copy
import hashlib
import os
import sys
import zlib

from . import manic_miner as mm

MENU = 'Enhanced movement'
WHAT = ('Changes only what is shown: every figure glides from one step of the game to the next, a pixel at a time, by the copper. The '
        'steps, their pace and the sound are the same; a figure is seen 30 to 45 ms later.')

LINES, WLINE = 312, 250
AT_WORK = 228, 251                         # a step's picture met by the beam here waits for the line to go by
CALCULATOR = 0x3700, 0x386E, 0x90DE31A9     # Sinclair's 48K ROM, where the hooks begin: the CRC-32 of what they take the place of
GAMELDIR, AFTER = 0x87AB, 0x87AD
OWN = range(0x5B40, 0x5C00)                 # the hooks' memory


class MovementPatch(mm.ManicMinerPatch):
    name = 'Manic Miner figures -> hardware sprites, moved between the steps by the copper'

    def __init__(self, prof=None):
        self.prof = prof or mm.load_profile()
        h = self.prof['smooth_hooks']
        self.rom_code = bytes.fromhex(h['rom'])
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.tail_addr = mm.TAIL_ADDR
        self.max_tail = OWN[0] - mm.TAIL_ADDR
        org = self.syms['rom_org']
        self.regblock = org + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (mm.ALT_PAGE, self.regblock)
        self.altrom = (org, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        lo, hi, crc = CALCULATOR
        if org != lo or zlib.crc32(bytes(rom[lo:hi])) != crc or any(b != 0xFF for b in rom[hi:self.regblock + 20]):
            raise ValueError('the ROM is not the 48K ROM the hooks were placed in')
        page = bytearray(rom[0x2000:0x4000])
        page[org - 0x2000:org - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, bytes.fromhex(old), b'\xCD' + self.syms[sym].to_bytes(2, 'little')) for a, (old, sym, _k) in mm.SITES.items()]
        self.extra_banks = {}


def write(z80, out):
    """The .nex as auto leaves it for its last step -> (what the boot check found wrong, the tail's place and length)."""
    from . import z80tonex as zt
    from .nextboot import check
    patch = MovementPatch()
    conv = zt.convert(z80, out, None, True, quiet=True, patch=patch)
    return check(out, z80, patch, (conv[1], conv[1] + len(conv[2]))), (conv[1], len(conv[2]))


def build(z80, out):
    """The finished .nex -> (its MD5, what the boot check found wrong)."""
    from . import buildcore
    bad, _tail = write(z80, out)
    buildcore.finish_outputs([out], z80=z80)                    # as every build: DivMMC automap off at the start; ValueError if it would not boot
    return hashlib.md5(open(out, 'rb').read()).hexdigest(), bad


# ---------------------------------------------------------------------------------------------
# The Next, with its copper
# ---------------------------------------------------------------------------------------------

class CopperState(mm.NextState):
    """mm.NextState + the line registers and the copper. A started list is run at once: self.shown = the 16 sprites' attributes after each
    frame's moves. self.faults: what a real copper or a real screen would not forgive."""

    def __init__(self, line=0):
        super().__init__()
        self.sel = 0
        self.line = line            # the beam's line; each read of 0x1F is a quarter of a line later
        self.quarter = 0
        self.copper, self.at, self.mode = bytearray(2048), 0, 0
        self.shown, self.faults = [], []
        self.begun_at = None        # the line the list before was stopped at
        self.lists = 0

    def nextreg(self, reg, val):
        if reg == 0x61:
            self.at = self.at & 0x700 | val
        elif reg == 0x62:
            self.at = self.at & 0xFF | (val & 7) << 8
            old, self.mode = self.mode, val >> 6
            if old and not self.mode:
                self.begun_at = self.line
            if self.mode and not old:
                if self.mode != 1:
                    self.faults.append('copper mode %d' % self.mode)
                self.run()
        elif reg in (0x60, 0x63):
            self.faults.append('the list written by NEXTREG')
        else:
            if self.mode and 0x34 <= reg <= 0x39:
                self.faults.append('a sprite written by the CPU while the copper is on')
            super().nextreg(reg, val)

    def port_out(self, port, val):
        if port == 0x243B:
            self.sel = val
        elif port == 0x253B:
            if self.sel != 0x60:
                self.faults.append('NextREG 0x%02X written by its port' % self.sel)
            elif self.mode:
                self.faults.append('the list written while it runs')
            self.copper[self.at] = val
            self.at = self.at + 1 & 2047
        else:
            super().port_out(port, val)

    def port_in(self, port):
        if port != 0x253B or self.sel not in (0x1E, 0x1F):
            self.faults.append('IN 0x%04X with NextREG 0x%02X' % (port, self.sel))
            return 0xFF
        if self.sel == 0x1E:
            return 0xFE | self.line >> 8            # the unused bits set: nothing may read them
        self.read = self.line
        v = self.line & 255
        self.quarter += 1
        if self.quarter == 4:
            self.quarter, self.line = 0, (self.line + 1) % LINES
        return v

    def run(self):
        """The list, word by word: WAIT 250 / moves, WAIT 100 / WAIT 250 / moves, .. HALT."""
        self.shown, waits, pc, idx = [], [], 0, 0
        self.lists += 1
        moved = 0
        while pc < 2048:
            hi, lo = self.copper[pc], self.copper[pc + 1]
            pc += 2
            if hi == 255 and lo == 255:
                break
            if hi & 0x80:
                line = (hi & 1) << 8 | lo
                if waits and waits[-1] == WLINE:
                    self.shown.append([list(a) for a in self.attr[:mm.NSPR]])
                waits.append(line)
                moved = 0
                continue
            if not waits or waits[-1] != WLINE:
                self.faults.append('a move at line %s' % (waits[-1:] or 'none'))
            moved += 1
            if hi == 0x34:
                idx = lo & 127
            elif 0x35 <= hi <= 0x39 or 0x75 <= hi <= 0x79:
                self.attr[idx][(hi & 0x3F) - 0x35] = lo
                if hi >= 0x75:
                    idx = idx + 1 & 127
            else:
                self.faults.append('the copper wrote NextREG 0x%02X' % hi)
            if moved > 400:
                self.faults.append('more moves than a line takes')
        else:
            self.faults.append('the list has no end')
        self.shown.append([list(a) for a in self.attr[:mm.NSPR]])
        if waits != [WLINE] + [100, WLINE] * (len(waits) // 2):
            self.faults.append('waits %s' % waits)


def togo(d, t):
    """Pixels still to go of d, t lines after the step's picture: the way goes at an even pace over 1368 lines, each pixel as soon as begun."""
    d = abs(d)
    return sum(t // 8 < {(2, 1): 85, (3, 2): 57, (3, 1): 114, (4, 3): 43, (4, 2): 85, (4, 1): 128}[d, k] for k in range(1, d))


def path(old, new, slow, line, groups):
    """The places a figure is to be shown at, one for each of the list's frames. old, new: (x, y) or None; line: the beam's at the step."""
    first = (WLINE - line) % LINES
    out = []
    for j in range(groups):
        dx, dy = (new[0] - old[0], new[1] - old[1]) if old else (0, 0)
        if abs(dx) > 2 or abs(dy) > 4:
            dx = dy = 0
        t = first // 8 * 8 + j * LINES
        rx = 1 if slow and dx else togo(dx, t)
        out.append((new[0] - (rx if dx > 0 else -rx), new[1] - (togo(dy, t) if dy > 0 else -togo(dy, t))))
    return out


def groups_of(line):
    """Frames in the list: until the longest way is done."""
    n, t = 1, (WLINE - line) % LINES // 8
    while t < 128:
        n, t = n + 1, t + 39
    return n


def at(attr):
    """The sprite's place on the paper."""
    return attr[0] + (attr[2] & 1) * 256 - 32, attr[1] - 32


def judge(patch, ns, figs, was, line):
    """One step's list against what it should be. figs: [(name or None, true shift, slow)] by slot; was: {name: (x, y)} of the step before.
    -> (faults, {name: (x, y)} now, counts)."""
    bad, now, c = list(ns.faults), {}, collections.Counter()
    ns.faults = []
    last = ns.shown[-1]
    if len(ns.shown) != groups_of(line):
        bad.append('%d frames in the list, not %d (line %d)' % (len(ns.shown), groups_of(line), line))
    for i, (name, shift, slow) in enumerate(figs[:mm.NSPR]):
        x, y = at(last[i])
        # a slow one ends a pixel behind: its new place is what the hooks noted
        tab = patch.syms['TAB'] + 5 * i
        new = ns.noted[tab - 0x5B40] + (ns.noted[tab - 0x5B40 + 2] & 1) * 256 - 32, ns.noted[tab - 0x5B40 + 1] - 32
        old = was.get(name) if name else None
        want = path((old[0] - shift, old[1]) if old else None, new, slow, line, len(ns.shown))
        got = [at(a[i]) for a in ns.shown]
        if got != want:
            bad.append('slot %d %s: shown %s, not %s (from %s to %s, line %d)' % (i, name, got, want, old, new, line))
        for p, q in zip(ns.shown, ns.shown[1:]):
            if [p[i][2] & 0xFE] + p[i][3:] != [q[i][2] & 0xFE] + q[i][3:]:
                bad.append('slot %d %s: its picture or colour changes in the list' % (i, name))
        if name:
            now[name] = (new[0] + shift, new[1])
        c['places'] += len(set(got))
        c['between'] += sum(g != new for g in got)
    for i in range(len(figs), mm.NSPR):
        if any(a[i][3] & 0x80 for a in ns.shown):
            bad.append('slot %d shows a figure this step has not' % i)
    return bad, now, c


# ---------------------------------------------------------------------------------------------
# The hooks alone
# ---------------------------------------------------------------------------------------------

class Bench:
    """The hooks on a machine of their own: note figures, hand over, look at the list."""

    def __init__(self, patch):
        from . import z80n
        self.patch, self.ns = patch, CopperState()
        self.mem = bytearray(mm._alt(patch)[:0x4000]) + bytearray(0xC000)
        self.mem[0x7000:0x8000] = bytes(i * 7 & 255 for i in range(4096))
        self.sim = mm._rw()(self.mem, {})
        ns = self.ns
        self.sim.set_tracer(type('T', (), {'read_port': lambda s, r, port: ns.port_in(port),
                                           'write_port': lambda s, r, port, v, *x: ns.port_out(port, v)})())
        z80n.install(self.sim, ns.nextreg)
        self.was, self.figs, self.put = {}, [], []
        self.call('e_hl40')

    def call(self, sym, end=None, **regs):
        """Run a hook from its symbol to its way out; every register it may not touch is looked at."""
        R = self.sim.registers
        names = dict(a=0, f=1, b=2, c=3, d=4, e=5, h=6, l=7, ixh=8, ixl=9, iyh=10, iyl=11)
        for i, k in enumerate(names):
            R[names[k]] = regs.get(k, 17 * i + 3 & 255)
        R[12], R[24] = 0x9D00, self.patch.syms[sym]
        self.mem[0x9D00:0x9D02] = b'\x34\x12'
        before = list(R[:12])
        ops, n = self.sim.opcodes, 0
        while R[24] not in (0x1234, end) and n < 60000:
            ops[self.mem[R[24]]]()
            n += 1
        assert n < 60000, sym
        return before, list(R[:12]), R[12]

    def note(self, name, kind, col, y, frame, slow=False):
        """A figure plotted by the game: kind hg, vg, wil, kst, kfl, item, port, eug."""
        m = self.mem
        a = 0x6000 | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | col
        k = name[1] if name else 0
        keep = None
        if kind in ('hg', 'vg'):
            iy = (0x80BE if kind == 'hg' else 0x80DD) + 7 * k
            m[iy] = 0x45 | (0x80 if slow else 0)
            keep = self.call('e_hg' if kind == 'hg' else 'e_sky', PLOT, iyh=iy >> 8, iyl=iy & 255, h=a >> 8, l=a & 255, d=0x81, e=frame * 32)
        elif kind in ('kst', 'kfl', 'eug'):
            keep = self.call('e_' + kind, PLOT, h=a >> 8, l=a & 255, d=0x81, e=0x40 if kind == 'kfl' else 0)
        elif kind == 'item':
            m[0x80A4] = 0x43
            keep = self.call('e_item', 0x92D5, iyh=0x80, iyl=0xA4, d=a >> 8, e=a & 255)
        elif kind == 'port':
            m[0x80B2], m[0x80B3] = a & 255, a >> 8
            self.call('e_port')
        else:
            m[0x806A], m[0x8069], m[0x806C], m[0x8068] = frame >> 2, frame & 3, 0xA0 | col, y * 2
            self.call('e_wil')
        if keep:
            assert keep[0] == keep[1], '%s: registers %s' % (kind, [i for i in range(12) if keep[0][i] != keep[1][i]])
        self.put.append((col * 8, y))
        self.figs.append((name, (frame & 3) * 2 if kind in ('hg', 'wil') else 0, slow))

    def step(self, line):
        """The picture copy with the beam on this line -> (faults, counts)."""
        ns = self.ns
        ns.line, ns.quarter, ns.begun_at = line, 0, None
        ns.noted = bytes(self.mem[0x5B40:0x5C00])
        self.mem[0x4000:0x5000] = bytes(4096)
        b, a, sp = self.call('e_blit', GAMELDIR)
        R = self.sim.registers
        hl, de, bc = R[6] << 8 | R[7], R[4] << 8 | R[5], R[2] << 8 | R[3]
        bad = []
        if (a[0], a[1], a[8:12], sp) != (b[0], b[1], b[8:12], 0x9D02) or not hl - 0x7000 == de - 0x4000 == 0x1000 - bc == self.patch.syms['PACE']:
            bad.append('registers %s sp %04X' % (a, sp))
        if self.mem[0x4000:de] != self.mem[0x7000:hl] or any(self.mem[de:0x5000]):
            bad.append('the first bytes of the picture')
        if ns.nr.get(7) != 0:
            bad.append('left at 28 MHz')
        if AT_WORK[0] <= ns.read <= AT_WORK[1] or ns.read != line and not AT_WORK[0] <= line <= AT_WORK[1]:
            bad.append('a list begun with the beam at line %d, met at %d' % (ns.read, line))
        for i, (x, y) in enumerate(self.put[:mm.NSPR]):
            if (ns.noted[5 * i] + (ns.noted[5 * i + 2] & 1) * 256, ns.noted[5 * i + 1]) != (x + 32, y + 32):
                bad.append('slot %d not noted where it was plotted' % i)
        self.put = []
        f, self.was, c = judge(self.patch, ns, self.figs, self.was, ns.read)
        self.figs = []
        return bad + f, c


PLOT = 0x8FF4                   # the game's own plotter, where a hook that hands a plot back jumps


def cases(patch=None, say=print):
    """-> Counter; keys ending in ! are failures."""
    patch = patch or MovementPatch()
    c, seen = collections.Counter(), []

    def tell(what, r):
        bad, n = r
        c[what] += 1
        c['places between'] += n['between']
        if bad:
            c[what + '!'] += 1
            if len(seen) < 6:
                seen.append('%s: %s' % (what, bad[0]))

    def step(b, what, line, *figs, look=True):
        for f in figs:
            b.note(*f)
        r = b.step(line)
        tell(what, r if look else ([], r[1]))
    W, H, V, K = ('wil', 0), ('hg', 0), ('vg', 0), ('kong', 0)
    # every line of the beam: Willy and three guardians each way at once
    b = Bench(patch)
    for line in range(LINES):
        step(b, 'every line, before', (line * 7) % LINES, (W, 'wil', 10, 40, 1), (H, 'hg', 12, 8, 6), (V, 'vg', 20, 50, 2), (('vg', 1), 'vg', 28, 60, 2))
        step(b, 'every line, moved', line, (W, 'wil', 10, 37, 2), (H, 'hg', 12, 8, 5), (V, 'vg', 20, 54, 3), (('vg', 1), 'vg', 28, 58, 3))
    # every way there is, and those there are not, from the four corners of the play area
    b = Bench(patch)
    n = 0
    for col, y in ((0, 5), (30, 5), (0, 107), (30, 107), (27, 60), (28, 60)):
        for dx in (-10, -6, -4, -2, 0, 2, 4, 6, 10):
            for dy in range(-5, 6):
                n += 1
                x0 = col * 8 + (0 if dx > 0 or not col else 6)
                x1 = min(max(x0 + dx, 0), 246)
                step(b, 'ways, before', n * 53 % LINES, (W, 'wil', x0 >> 3, y, x0 >> 1 & 3), (V, 'vg', col, y, 0))
                step(b, 'ways', n * 31 % LINES, (W, 'wil', x1 >> 3, y + dy, x1 >> 1 & 3), (V, 'vg', col, y + dy, 1))
    # over the edge of a cell, both ways, and round the count of steps (256)
    b = Bench(patch)
    pos = 0
    for n in range(600):
        pos += 1 if n % 232 < 116 else -1                                      # 2 pixels a step across 29 columns and back
        fr, col = pos & 3, pos >> 2
        step(b, 'across the cavern and back', n * 97 % LINES, (W, 'wil', col, 104, fr if n % 232 < 116 else fr + 4),
             (H, 'hg', col, 24, fr if n % 232 < 116 else fr + 4))
    # a slow guardian: moves every other step, is shown a pixel a step
    b, pos, xs = Bench(patch), 20, []
    for n in range(60):
        pos += n & 1 if n < 30 else -(n & 1)
        step(b, 'slow guardian', n * 41 % LINES, (H, 'hg', pos >> 2, 48, pos & 3 if n < 30 else (pos & 3) + 4, True))
        xs += [at(s[0])[0] + (pos & 3) * 2 for s in b.ns.shown]
    c['slow guardian: a pixel at a time' + ('' if max(abs(p - q) for p, q in zip(xs, xs[1:])) <= 1 else '!')] += 1
    # turned round: same place, other picture
    b = Bench(patch)
    step(b, 'turned round', 10, (H, 'hg', 9, 40, 3), (W, 'wil', 9, 90, 2))
    step(b, 'turned round', 140, (H, 'hg', 9, 40, 7), (W, 'wil', 9, 90, 6))
    step(b, 'turned round', 290, (H, 'hg', 9, 40, 6), (W, 'wil', 9, 90, 5))
    # an item taken: the figures behind it change slots and still come from their own places
    b = Bench(patch)
    items = [(None, 'item', c_, 16, 0) for c_ in (3, 9, 15, 21, 27)]
    port = (None, 'port', 29, 96, 0)
    for n in range(6):
        step(b, 'item taken', 60 * n, (W, 'wil', 5, 80, 0 + n % 2), *items[n:], (V, 'vg', 20, 20 + 3 * n, n & 3), (('vg', 1), 'vg', 24, 90 - 4 * n, n & 3), port)
    # Kong stands, falls, is gone; Skylabs fall, land, come again elsewhere
    b = Bench(patch)
    for n in range(26):
        step(b, 'Kong falls', n * 77 % LINES, (W, 'wil', 18, 24, 3), ((K, 'kst', 15, 0, 0) if n < 3 else (K, 'kfl', 15, 4 * (n - 2), 0)))
    step(b, 'Kong gone', 5, (W, 'wil', 18, 24, 3))
    b = Bench(patch)
    for n in range(60):
        k = n % 20
        step(b, 'Skylab lands', n * 59 % LINES, (V, 'vg', 1 + 8 * (n // 20), min(4 * k, 48), max(0, k - 12)), (('vg', 1), 'vg', 11 + 8 * (n // 20), min(k, 12), 0))
    # died: some figures are not plotted that step; the cavern again; another cavern; put elsewhere
    b = Bench(patch)
    step(b, 'died', 30, (W, 'wil', 10, 40, 1), (H, 'hg', 12, 40, 3), (V, 'vg', 20, 50, 2), port)
    step(b, 'died', 200, (W, 'wil', 10, 40, 2), (H, 'hg', 12, 40, 2))
    step(b, 'back after a step away', 100, (W, 'wil', 10, 40, 3), (H, 'hg', 12, 40, 1), (V, 'vg', 20, 53, 3), port)
    for sym in ('e_cav', 'e_hl40', 'e_de82'):
        b.call(sym, 0x8A75)
        ok = not any(a[3] & 0x80 for a in b.ns.attr[:16]) and b.ns.mode == 0 and not b.mem[0x5BFF] and b.ns.nr[7] == 0
        c['%s hides all, copper off%s' % (sym, '' if ok else '!')] += 1
        b.was = {}
        step(b, 'first step of a cavern', 77, (W, 'wil', 10, 41, 3), (H, 'hg', 12, 40, 0), (V, 'vg', 20, 53, 3), port)
        step(b, 'second step', 177, (W, 'wil', 11, 41, 0), (H, 'hg', 12, 40, 1), (V, 'vg', 20, 49, 0), port)
    step(b, 'put elsewhere', 177, (W, 'wil', 3, 41, 0), (H, 'hg', 20, 40, 1), (V, 'vg', 20, 90, 0), port)
    # more figures than slots
    b = Bench(patch)
    many = [(('hg', k), 'hg', 4 + k, 8 * k, 1) for k in range(4)] + [(('vg', k), 'vg', 14 + k, 8 * k, 1) for k in range(4)] + items * 2
    step(b, 'table full', 20, (W, 'wil', 1, 3, 1), *many)
    step(b, 'table full', 120, (W, 'wil', 1, 3, 2), *many)
    step(b, 'no figures', 120)
    for s in seen:
        say('            ' + s)
    return c


def broken(patch=None):
    """Builds broken on purpose, each of which the cases must fail: [(name, patch)]."""
    patch, out = patch or MovementPatch(), []
    for name, old, new in (
            ('the copper not stopped before the list is made', 'ed916200ed916100', '0000000000000000'),
            ('no wait for the beam to pass the line', 'd6e4fe1838', 'd6e4fe0038'),
            ('a frame not counted: WAIT 100 made WAIT 250', '3e80ed793e64ed79', '3e80ed793efaed79'),
            ('two pixels: the second too soon', 'fe55', 'fe35'),
            ('a figure put far away still glides', 'c602fe05', 'c602feff'),
            ('hide leaves the copper on', 'f5ed916200', 'f500000000'),
            ('the last places kept in a new cavern', '772c10fc', '002c10fc'),
            ('a slow guardian moved as a fast one', 'cb7828', 'cb7818')):
        old, new = bytes.fromhex(old), bytes.fromhex(new)
        q, page = copy.copy(patch), bytearray(patch.page)
        i = patch.page.index(old, patch.syms['rom_org'] - 0x2000)
        page[i:i + len(old)] = new
        q.page = bytes(page)
        out.append((name, q))
    return out


def fails(patch):
    """What the cases find in a patch: how many, of which kind."""
    try:
        return {k: v for k, v in cases(patch, say=lambda s: None).items() if k.endswith('!')}
    except AssertionError as e:
        return {'a hook never came back or lost a register: %s!' % e: 1}


# ---------------------------------------------------------------------------------------------
# The whole game
# ---------------------------------------------------------------------------------------------

class Side:
    """One of the three games: original, build without, build with."""

    def __init__(self, ram, regs, vals, patch, i=0):
        from . import z80n
        self.mem = bytearray(ram) if patch is None else bytearray(mm._alt(patch)[:0x4000]) + bytearray(ram[0x4000:])
        self.i, self.over, self.vals, self.patch, self.figs, self.hid = i, False, vals, patch, [], False
        self.ns = CopperState() if isinstance(patch, MovementPatch) else mm.NextState()
        if patch:
            for a, old, new in patch.sites:
                for k in range(len(new)):
                    if new[k] != old[k]:                # a cheat may hold a byte both have: No horizontal guardians, a RET at 0x8DEB
                        self.mem[a + k] = new[k]
        self.sim = mm._rw()(self.mem, {})
        self.sim.registers[:] = regs
        self.sim.set_tracer(self)
        if patch:
            z80n.install(self.sim, self.ns.nextreg)
            self.sites = {a: k for a, k in mm.SITE_KIND.items() if k not in ('blit', 'attr')}
        else:
            self.sites = {}

    def read_port(self, r, port):
        if port == 0x253B and isinstance(self.ns, CopperState):
            return self.ns.port_in(port)
        if self.i >= len(self.vals):
            self.over = True
            return 0xFF
        self.i += 1
        return self.vals[self.i - 1]

    def write_port(self, r, port, value, *x):
        self.ns.port_out(port, value)

    def to(self, end):
        R, ops, mem, sites = self.sim.registers, self.sim.opcodes, self.mem, self.sites
        while R[24] != end and not self.over:
            pc = R[24]
            if pc in sites and mem[pc] == 0xCD:
                self.met(sites[pc], R)
            ops[mem[pc]]()

    def met(self, kind, R):
        m = self.mem
        if kind in ('hg', 'sky', 'vg'):
            f = ('hg' if kind == 'hg' else 'vg', R[11]), (R[5] >> 5 & 3) * 2 if kind == 'hg' else 0, kind == 'hg' and m[R[10] << 8 | R[11]] > 127
        elif kind == 'wil':
            f = ('wil', 0), (m[0x8069] & 3) * 2, False
        elif kind in ('kst', 'kfl'):
            f = ('kong', 0), 0, False
        elif kind in ('item', 'port', 'eug'):
            f = None, 0, False
        else:
            self.hid, self.figs = True, []
            return
        self.figs.append(f)


def states(z80, rzx, every=330, stop=None):
    """The original alone: its state at every so many picture copies, so that the parts of a recording can be checked side by side.
    -> (the recording's inputs, [(steps before, RAM, registers, inputs read)], steps in all)"""
    vals = mm.inputs_of(rzx)
    from .machine import Machine
    m = Machine(z80)
    s = Side(bytes(m.sim.memory), list(m.sim.registers), vals, None)
    out, n = [(0, bytes(s.mem), list(s.sim.registers), 0)], 0
    while True:
        s.to(0x87A2)
        if s.over or n == stop:
            return vals, out, n
        n += 1
        if n % every == 0:                      # at the game's next look at a cavern or not: the hooks start with nothing noted
            s.to(0x873F)
            out.append((n, bytes(s.mem), list(s.sim.registers), s.i))
        s.sim.opcodes[s.mem[s.sim.registers[24]]]()


def check(ram, regs, vals, i=0, steps=None, say=print):
    """Original, build without, build with, on the same inputs from the same state -> Counter; keys ending in ! are failures."""
    new, old = MovementPatch(), mm.ManicMinerPatch()
    mm._prepare(new)
    mm._prepare(old)
    o, p, q = Side(ram, regs, vals, None, i), Side(ram, regs, vals, old, i), Side(ram, regs, vals, new, i)
    c, ex, was, n = collections.Counter(), [], {}, 0
    q.mem[0x5BF0] = 0
    site = {a + k for a, _x, b in new.sites for k in range(len(b))}
    free = [r for r in mm.CMP if r not in (1, 6, 7)]

    def fail(k, *info):
        c[k + '!'] += 1
        if len(ex) < 8:
            ex.append((n, k) + info)
    while steps is None or n < steps:
        for s in (o, p, q):
            s.to(0x87A2)
        if o.over or p.over or q.over:
            break
        n += 1
        line = q.ns.line = n * 137 % LINES
        q.ns.quarter = 0
        q.ns.noted = bytes(q.mem[0x5B40:0x5C00])
        for s in (o, p, q):
            s.to(AFTER)
        A, B = o.sim.registers, q.sim.registers
        if any(A[r] != B[r] for r in free) or (A[1] ^ B[1]) & 0xD7:
            fail('registers', [r for r in mm.CMP if A[r] != B[r]])
        if o.i != q.i or o.i != p.i:
            fail('inputs', o.i, p.i, q.i)
        sp = A[12]
        if o.mem[0x5C00:sp - 64] != q.mem[0x5C00:sp - 64] or o.mem[sp:] != q.mem[sp:]:
            d = [a for a in range(0x5C00, 0x10000) if o.mem[a] != q.mem[a] and not sp - 64 <= a < sp and a not in site]
            if d:
                fail('memory', len(d), hex(d[0]))
        if p.mem[0x4000:0x5B00] != q.mem[0x4000:0x5B00]:
            fail('the screen is not that of the build without')
        if q.hid:
            was, q.hid = {}, False
        if o.mem[0x8407] != c['_cavern']:
            c['_cavern'] = o.mem[0x8407]
        c['steps in cavern %d' % o.mem[0x8407]] += 1
        # the last places of the list = the sprites of the build without, but for a slow guardian's pixel
        for k, (a, b) in enumerate(zip(p.ns.attr, q.ns.shown[-1])):
            slow = k < len(q.figs) and q.figs[k][2]
            (ax, ay), (bx, by) = at(a), at(b)
            same = ay == by and abs(ax - bx) <= slow and [a[2] & 0xFE] + a[3:] == [b[2] & 0xFE] + b[3:]
            if a[3] >> 7 != b[3] >> 7 or a[3] & 0x80 and not same:
                fail('last place', k, list(a), list(b))
        if p.ns.pat != q.ns.pat or p.ns.pal != q.ns.pal:
            fail('patterns or palette')
        bad, was, k = judge(new, q.ns, q.figs, was, q.ns.read)
        for x in bad:
            fail('movement', x)
        c['places shown'] += k['places']
        c['places between'] += k['between']
        c['figures'] += len(q.figs)
        c['steps'] = n
        o.figs, p.figs, q.figs = [], [], []
    c['inputs'] = o.i
    del c['_cavern']
    for x in ex:
        say('            %s' % (x,))
    return c


def part(ram, regs, vals, i, steps):
    said = []
    return check(ram, regs, vals, i, steps, said.append), said


def whole(z80, rzx, pool, steps=None):
    """One recording, in parts side by side, each from the original's own state there -> a future's list to give to joined()."""
    vals, at, n = states(z80, rzx, stop=steps)
    ends = [a[0] for a in at[1:]] + [n]
    return n, [pool.submit(part, ram, regs, vals, i, end - k) for (k, ram, regs, i), end in zip(at, ends) if end > k]


def joined(job):
    """-> (Counter over the parts, what they said)."""
    n, parts = job
    c, said = collections.Counter(), []
    for f in parts:
        k, s = f.result()
        k.pop('inputs')
        c += k
        said += s
    if c['steps'] != n:
        c['steps left out!'] = n - c['steps']
    return c, said


def workers():
    """A quarter of the machine's processors, at least one: this runs beside other work."""
    return max(1, (os.cpu_count() or 1) // 4)


def run(z80, rzxs, say, quick=None):
    """The option's whole proof, for auto: the cases, the broken builds, every recording. -> passed"""
    ok = True
    c = cases(say=say)
    bad = {k: v for k, v in c.items() if k.endswith('!')}
    ok = ok and not bad
    say('Movement  : the hooks alone, %d steps of made-up figures, %d places between -> %s' % (
        sum(v for k, v in c.items() if k != 'places between'), c['places between'], 'PASS' if not bad else 'FAIL %s' % bad))
    with concurrent.futures.ProcessPoolExecutor(workers()) as pool:
        neg = [(name, pool.submit(fails, q)) for name, q in broken()]
        jobs = [(r, whole(z80, r, pool, quick and max(1, quick // 5))) for r in rzxs]       # a step is 4 to 5 frames
        for name, f in neg:
            got = f.result()
            ok = ok and bool(got)
            say('Negative  : movement, %s -> %s' % (name, 'DETECTED %s' % str(sorted(got.items()))[:160] if got else 'NOT DETECTED!'))
        for r, job in jobs:
            c, said = joined(job)
            bad = {k: v for k, v in c.items() if k.endswith('!')}
            ok = ok and not bad and c['steps'] > 0
            for s in said:
                say(s)
            say('Movement  : %s  whole game beside the original and the build without it: %d steps, %d figures, %d places between, %d caverns -> %s' % (
                os.path.basename(r), c['steps'], c['figures'], c['places between'], sum(k.startswith('steps in cavern') for k in c),
                'IDENTICAL but for the ways between' if not bad else 'FAILED %s' % bad))
    return ok


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('what', choices=('build', 'cases', 'check'))
    ap.add_argument('files', nargs='*')
    ap.add_argument('-o', '--out')
    a = ap.parse_args(argv)
    if a.what == 'build':
        md5, bad = build(a.files[0], a.out)
        print('%s  %s  boot %s' % (os.path.basename(a.out), md5, bad or 'OK'))
        return bool(bad)
    ok = run(a.files[0] if a.files else None, a.files[1:] if a.what == 'check' else [], print)
    print('PASSED' if ok else 'FAILED')
    return not ok


if __name__ == '__main__':
    sys.exit(main())
