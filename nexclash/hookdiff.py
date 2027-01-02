"""`python -m nexclash.hookdiff ORIGINAL.z80 BUILD.nex [--frames N] [--start S] [--keys K] [--samples N] [--json F]` -
hook differential tester: every hook against the original routine from the same game state, over inputs the runs never reached.

A hook encodes assumptions about the game's state (a row table's order, a box hiding the figure, the sprite's Y). A verify checks
the states a recording reaches; a state no run reaches (a table the game reverses later, a message box clear of the figure) is
never compared. This tester needs no recording: the snapshot and the game's own code.

1. Lockstep. The original runs from the snapshot in the simulator (its own clock: interrupts every 69,888 T, HALT sleeps; keys
   held as pacerun presses them). Each frame's interrupt is a game point: (PC, times that PC ran since the last point). The build
   (the .nex booted to the snapshot's PC, pacerun.converted_sim; a build whose start-up hands over elsewhere: start_sides,
   its own start snapshot beside it or meet() at its first game instruction) runs locked to those points: it takes each interrupt when its
   game code reaches the same point, never on its own clock, and its game code reads the original's port values in order. So
   both run the same game, however long the hooks take. A frame end inside a hooked routine (a site: a build byte the original
   runs) waits for the routine's return in both. After each interrupt routine returns, the VISIBLE pictures are compared.
2. Visible picture. Original: the ULA screen shown (bank 7 when 7FFD bit 3). Build: its ULA screen and the sprite layer (pattern
   RAM, attributes by port 0x57 / NEXTREG 0x35-0x39 / 0x75-0x79, anchors and relatives, mirror, rotate, scale, transparency,
   NR 0x15, clip window). A pixel counts as ink only where its cell's ink and paper differ. Colours are not compared (the build
   removes the clash on purpose; visiblecheck covers colour cells). Two-way figure presence:
   - a pixel the two ULA screens differ in must lie under an opaque sprite pixel (the build shows a figure there instead):
     else `missing` (the original shows ink the build does not: a figure gone, a box hiding him) or `left over` (the build's
     screen shows ink the original does not);
   - a sprite figure (touching sprites) over pixels the two screens agree in, unless the ULA ink under it has the figure's shape
     (a build that keeps the figure on the ULA too), is a `ghost`: a figure the original no longer draws (a box over it);
   - `mirror`: the difference under a figure is covered much better by the figure flipped.
3. Hook input audit. Inside each hooked routine (site to its caller's return) the original's data reads are traced: tables (8 or
   more bytes in a run), flags (two values seen), positions (more), entry registers. Every code location that writes them: the
   traced writers (run) and a static scan of the game's code (absolute stores to them, 16-bit immediates pointing into a table
   with a store after): a writer no run executed is UNPROVEN.
4. Differential driver. At sampled frames both machines are saved and forked. Real states first: each writer of a hook's
   inputs is driven through the game's own callers (call graph, level 1 then 2, the routine that calls most first; a guard flag
   before it toggled when needed), run on BOTH sides (the build fed the original's port log); a caller whose result changes
   when the registers are scrambled is register-fed and not used. Then invented states: a table reversed or its halves
   swapped, flags toggled, positions at their extremes, entry registers. A fault counts only when the same fork without the
   variation is clean; only real states (the baseline, a driven writer whose fork kept the lockstep) make a FAULT, invented
   ones are `Lead` lines.
5. Start and play (no recording): `--start auto` tries START_LADDER on the original alone and keeps the start that runs the most
   hooked addresses (none does: every single key in turn, MASH_KEYS); without `--keys`, fire is held with LEFT and RIGHT in
   turn and ENTER tapped now and then.

Not modelled: Layer 2, the tilemap and the ULA switched off (frames not compared, said), DMA timing, contention, 128K
original's frame length (48K timing both sides). Exit 0 PASS, 1 FAULT, 2 not run or NOT REACHED (own bytes, none ran).
"""
import argparse
import collections
import copy
import json
import os
import sys
import time

from . import bank128

GAME, ATTR, SCREEN_END = 0x4000, 0x5800, 0x5B00
FRAME_T = 69888
INT_T = 32
ISR_LIMIT = 60000            # instructions an interrupt routine may run before the picture is read anyway
SPAN_LIMIT = 40000           # a site that does not return within this many game instructions is not waited for; the next
                             # point then counts every arrival (inside spans too), as a cut point (PC, 0) is any loop pass
WINDOW_LIMIT = 4             # the build may run this many times the original's window (+ SLACK) before it is said to desync
SLACK = 200000
MIN_BLOB = 6                 # differing pixels in one 8-connected group before it is a fault (smaller: an edge, a dot)
MIN_MAJOR = 12               # a difference at least 4 x 4 pixels and this many is a figure-sized fault (else minor: a line, dots)
MIN_FIGURE = 16              # opaque pixels of a sprite figure before it can be a ghost
FORK_FRAMES = 3
FAR_SP = 0x800               # a stack goes no deeper than this inside one routine (left())
TABLE_RUN = 8
TABLE_REACH = 384          # a table the routine indexes runs past the entries one run read: a pointer this near is into it
SCRAMBLE = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11) + tuple(range(16, 24))   # registers a driver must not take input from
NEAR = 8                    # a sprite figure within this many pixels of missing ink: shown but placed off (minor)
WHOLE_PX = 6144                          # a difference this big over half the screen: another picture, never a figure
MAX_VARIANTS = 28
MAX_WRITERS = 24            # the game's own writer routines run per sample frame
MAX_INVENTED = 12           # invented inputs (tables reversed, flags, scalars, registers) per sample frame: leads only
STOP_LIMIT = 300000          # a writer routine run as a variation: instructions before it is given up
KINDS = ('missing', 'left over', 'ghost', 'mirror')


# ------------------------------------------------------------------ the sprite layer

def clip_box(clip, nr15):
    """The sprite clip window (NR 0x19's four bytes x1, x2, y1, y2) as the paper pixels it shows: (x1, y1, x2, y2) inclusive
    over the 256 x 192 paper; with sprites over the border (NR 0x15 bit 1) X is in units of two dots and both from the border."""
    x1, x2, y1, y2 = clip
    if nr15 & 2:
        x1, x2, y1, y2 = 2 * x1 - 32, 2 * x2 + 1 - 32, y1 - 32, y2 - 32
    return max(x1, 0), max(y1, 0), min(x2, 255), min(y2, 191)


class Sprites:
    """The Next's sprite layer as the build's ports and NEXTREGs set it: 128 attribute lists, 16K pattern RAM, the attribute
    and pattern indexes, NR 0x15 / 0x4B / clip window from the NextReg state."""

    def __init__(self):
        self.attrs = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pattern = bytearray(16384)
        self.pidx = self.aidx = self.abyte = 0
        self.clip = [0, 255, 0, 191]
        self.cidx = 0

    def copy(self):
        s = Sprites.__new__(Sprites)
        s.attrs = [list(a) for a in self.attrs]
        s.pattern = bytearray(self.pattern)
        s.pidx, s.aidx, s.abyte, s.clip, s.cidx = self.pidx, self.aidx, self.abyte, list(self.clip), self.cidx
        return s

    def port(self, port, v):
        lo = port & 0xFF
        if port == 0x303B:
            self.pidx = (v & 63) << 8 | (128 if v & 128 else 0)
            self.aidx, self.abyte = v & 127, 0
        elif lo == 0x5B:
            self.pattern[self.pidx] = v
            self.pidx = (self.pidx + 1) & 0x3FFF
        elif lo == 0x57:
            n = self.aidx
            self.attrs[n][self.abyte] = v
            self.abyte += 1
            if self.abyte == 4 and not self.attrs[n][3] & 0x40:
                self.attrs[n][4] = 0
                self.abyte = 5
            if self.abyte == 5:
                self.aidx, self.abyte = (n + 1) & 127, 0

    def nextreg(self, reg, v):
        if reg == 0x34:
            self.aidx = v & 127
        elif 0x35 <= reg <= 0x39:
            self.attrs[self.aidx][reg - 0x35] = v
            if reg == 0x38 and not v & 0x40:
                self.attrs[self.aidx][4] = 0
        elif 0x75 <= reg <= 0x79:
            self.attrs[self.aidx][reg - 0x75] = v
            if reg == 0x78 and not v & 0x40:
                self.attrs[self.aidx][4] = 0
            self.aidx = (self.aidx + 1) & 127
        elif reg == 0x19:
            self.clip[self.cidx] = v
            self.cidx = (self.cidx + 1) & 3
        elif reg == 0x1C and v & 2:
            self.cidx = 0

    def render(self, nr):
        """-> {(x, y): sprite number} of opaque sprite pixels over the 256 x 192 paper (later sprites on top)."""
        out = {}
        if not nr.get(0x15, 0) & 1:
            return out
        cx1, cy1, cx2, cy2 = clip_box(self.clip, nr.get(0x15, 0))
        tr = nr.get(0x4B, 0xE3)
        anchor = None
        for n, a in enumerate(self.attrs):
            rel = a[3] & 0x40 and (a[4] & 0xC0) == 0x40
            if not rel:
                x = a[0] | (a[2] & 1) << 8
                y = a[1] | ((a[4] & 1) << 8 if a[3] & 0x40 else 0)
                four = bool(a[3] & 0x40 and a[4] & 0x80)
                n6 = bool(four and a[4] & 0x40)
                sx, sy = (1 << ((a[4] >> 3) & 3), 1 << ((a[4] >> 1) & 3)) if a[3] & 0x40 else (1, 1)
                vis = bool(a[3] & 0x80)
                mx, my, rot = a[2] & 8, a[2] & 4, a[2] & 2
                pal = a[2] >> 4
                anchor = (x, y, four, vis, mx, my, rot, pal, a[3] & 63, a[3] & 0x40 and a[4] & 0x20)
                pat = a[3] & 63
            else:
                if anchor is None or not anchor[3]:
                    continue
                ax, ay, four, avis, amx, amy, arot, apal, apat, unified = anchor
                ox, oy = a[0] - 256 if a[0] & 128 else a[0], a[1] - 256 if a[1] & 128 else a[1]
                mx, my, rot = a[2] & 8, a[2] & 4, a[2] & 2
                if unified:
                    if arot:
                        ox, oy = -oy, ox
                    if amx:
                        ox = -ox
                    if amy:
                        oy = -oy
                    mx, my, rot = mx ^ amx, my ^ amy, rot ^ arot
                x, y = (ax + ox) & 511, (ay + oy) & 511
                pal = (a[2] >> 4) + (apal if a[2] & 1 else 0)
                pat = (a[3] & 63) + (apat if a[4] & 1 else 0)
                n6 = bool(four and a[4] & 0x20)
                sx, sy = 1 << ((a[4] >> 3) & 3), 1 << ((a[4] >> 1) & 3)
                vis = bool(a[3] & 0x80)
            if not vis:
                continue
            base = (pat & 63) << 8 | (128 if n6 else 0)
            pt = self.pattern
            for j in range(16):
                for i in range(16):
                    u, v = (15 - i if mx else i), (15 - j if my else j)
                    if rot:
                        u, v = v, 15 - u
                    if four:
                        b = pt[(base + v * 8 + u // 2) & 0x3FFF]
                        c = b >> 4 if not u & 1 else b & 15
                        if c == tr & 15:
                            continue
                    elif pt[(base + v * 16 + u) & 0x3FFF] == tr:
                        continue
                    for dy in range(sy):
                        py = (y + j * sy + dy - 32) & 511
                        if py > 255:
                            py -= 512
                        if not cy1 <= py <= cy2:
                            continue
                        for dx in range(sx):
                            px = (x + i * sx + dx - 32) & 511
                            if px > 300:
                                px -= 512
                            if cx1 <= px <= cx2:
                                out[(px, py)] = n
        return out


# ------------------------------------------------------------------ the two machines

def tap_class(base):
    return type('Tap' + base.__name__, (base,), {})


class Side:
    """One run: the original (st None) or the build (st = the Next state). Game memory 0x4000-0xFFFF as the game sees it."""

    def __init__(self, sim, st=None, build=False, hook_code=None, flat=False):
        self.sim, self.R, self.mem, self.st = sim, sim.registers, sim.memory, st
        self.build, self.flat, self.hook_code = build, flat, hook_code
        from .pacerun import game_page
        self.own_page = game_page(st) if build and st.get('mmu') else None
        self.cyc, self.next_int = 0, FRAME_T
        if build:
            st.setdefault('sprites', Sprites())
            st.setdefault('_nrpos', 0)
        self.cur = [0]
        self.reading = None          # a set: data reads go here (the audit, inside a site)
        self.watch, self.writers = set(), {}
        self.is128 = not build and not isinstance(self.mem, list)
        self.span = False
        self.hook = False                       # the build: is hook code running (note_hooks)
        self.mine, self.fresh, self.mate, self.wrote = set(), set(), {}, (None, 0, None)

    # memory
    def peek(self, a):
        return self.mem[a & 0xFFFF]

    def poke(self, a, v):
        self.mem[a & 0xFFFF] = v

    def bank(self):
        if self.build:
            return None if self.flat else self.st['mmu'][6] // 2
        return self.mem.o7ffd & 7 if self.is128 else None

    def ram(self):
        """The original's game memory as bytes: 0x5B00-0xFFFF (48K) or the 8 banks + the 7FFD value (128K)."""
        if self.is128:
            return (b''.join(bytes(b) for b in self.mem.banks), self.mem.o7ffd)
        return (bytes(list.__getitem__(self.mem, slice(SCREEN_END, 0x10000))), None)

    def screen(self):
        if self.is128:
            b = 7 if self.mem.o7ffd & 8 else 5
            return bytes(self.mem.banks[b][0:6912])
        if self.build and not self.flat:
            st = self.st
            pg = 14 if bank128.next_shadow(st) else 10
            return bytes(st['pages'].get(pg, bytes(8192))[0:6912])
        return bytes(list.__getitem__(self.mem, slice(GAME, SCREEN_END)))

    def note_hooks(self, banked):
        """The build, from now on: the game memory its hook code writes (while self.hook). self.fresh = the addresses since the last game point,
        self.mine = those of the steps before, self.mate = where the other half of a 16-bit write stands (+1, -1). Named as Run.sync() names
        them (banked: a 128K game, (bank, address) above 0xC000)."""
        self.hook = False
        self.mine, self.fresh, self.mate, self.wrote = set(), set(), {}, (None, 0, None)
        base, side = type(self.mem), self
        if base is list or 'noted' in base.__dict__:
            return
        home = {5: GAME, 2: 0x8000} if banked else {5: GAME, 2: 0x8000, 0: 0xC000}

        def put(m, a, v):
            if side.hook:
                n = a
                if not side.flat:
                    page = side.st['mmu'][a >> 13]
                    k, off = page >> 1, (page & 1) << 13 | a & 0x1FFF
                    n = home[k] + off if k in home else (k, 0xC000 + off)
                side.fresh.add(n)
                t, (then, was, name) = side.R[25], side.wrote
                if t == then and abs(a - was) == 1:      # one instruction, two bytes: a word
                    side.mate[n], side.mate[name] = was - a, a - was
                else:
                    side.mate.pop(n, None)
                side.wrote = t, a, n
            base.__setitem__(m, a, v)
        self.mem.__class__ = type('Noted' + base.__name__, (base,), {'__setitem__': put, 'noted': True})

    def layers(self):
        """None, or why the build's picture is not modelled (another layer shown)."""
        if not self.build:
            return None
        nr, ports = self.st['nr'], self.st.get('ports', {})
        if ports.get(0x123B, 0) & 2 or nr.get(0x69, 0) & 0x80:
            return 'Layer 2 shown'
        if nr.get(0x6B, 0) & 0x80:
            return 'tilemap shown'
        if nr.get(0x68, 0) & 0x80:
            return 'ULA off'
        return None

    @property
    def sprites(self):
        return self.st['sprites']

    def sync_nr(self):
        sync_nr(self.st)

    def picture(self):
        scr = self.screen()
        if not self.build:
            return scr, None, None
        self.sync_nr()
        why = self.layers()
        return scr, (None if why else self.sprites.render(self.st['nr'])), why

    # state
    def save(self):
        R = list(self.R)
        if self.is128:
            return ('128', [bytes(b) for b in self.mem.banks], self.mem.o7ffd, R, self.cyc, self.next_int)
        if not self.build or self.flat:
            st = None if not self.build else copy.deepcopy({k: v for k, v in self.st.items() if k not in ('nrlog', 'sprites', 'dma')})
            if st is not None:
                st['sprites'] = self.sprites.copy()
            return ('48', bytes(list.__getitem__(self.mem, slice(0, 0x10000))), st, R, self.cyc, self.next_int)
        self.sync_nr()
        pages = {k: bytes(v) for k, v in self.st['pages'].items()}
        st = copy.deepcopy({k: v for k, v in self.st.items() if k not in ('R', 'mem', 'pages', 'nrlog', 'sprites', 'dma')})
        return ('nex', pages, st, R, self.cyc, self.next_int, self.sprites.copy())

    def restore(self, s):
        kind = s[0]
        if kind == '128':
            _, banks, o7, R, self.cyc, self.next_int = s
            for b, d in zip(self.mem.banks, banks):
                b[:] = d
            self.mem.out7ffd(o7)
        elif kind == '48':
            _, mem, st, R, self.cyc, self.next_int = s
            list.__setitem__(self.mem, slice(0, 0x10000), list(mem))
            if st is not None:
                for k, v in copy.deepcopy(st).items():
                    self.st[k] = v
                self.st['sprites'] = st['sprites'].copy()
                self.st['_nrpos'] = len(self.st['nrlog'])
        else:
            _, pages, st, R, self.cyc, self.next_int, spr = s
            pg = self.st['pages']
            for k in [k for k in pg if k not in pages]:
                del pg[k]
            for k, v in pages.items():
                if k in pg:
                    pg[k][:] = v
                else:
                    pg[k] = bytearray(v)
            for k, v in copy.deepcopy(st).items():
                self.st[k] = v
            self.st['sprites'] = spr.copy()
            self.st['_nrpos'] = len(self.st.get('nrlog', ()))
        self.R[:] = R

    # memory tracing (the original only)
    def trace_on(self):
        cls, side = type(self.mem), self
        base = cls.__mro__[1]
        get, put = base.__getitem__, base.__setitem__

        def g(m, a):
            r = side.reading
            if r is not None and not 0 <= a - side.cur[0] < 4:      # not the instruction's own bytes
                r.add(a)
            return get(m, a)

        def p(m, a, v):
            if a in side.watch:
                side.writers.setdefault(a, set()).add(side.cur[0])
            put(m, a, v)
        cls.__getitem__, cls.__setitem__ = g, p


def take_int(R, mem):
    """Accept an interrupt now (the lockstep decides when; skoolkit's own test of the previous opcode is not wanted)."""
    pc = R[24]
    if R[27] == 2:
        v = 255 + 256 * R[14]
        to = mem[v] + 256 * mem[(v + 1) % 65536]
    else:
        to = 56
    sp = (R[12] - 2) % 65536
    R[12] = sp
    mem[sp] = pc & 255
    mem[(sp + 1) % 65536] = pc >> 8
    R[24], R[26], R[28] = to, 0, 0
    R[25] += 19 if R[27] == 2 else 13


def sync_nr(st):
    """NEXTREG writes since the last call into the sprite model, in order (boot()'s nextreg logs every write)."""
    log, spr = st.get('nrlog'), st['sprites']
    if log is None:
        return
    for reg, v in log[st.get('_nrpos', 0):]:
        spr.nextreg(reg, v)
    st['_nrpos'] = len(log)
    if len(log) > 50000:
        del log[:]
        st['_nrpos'] = 0


def sprite_write(st, port, value, mem=None):
    """A port write the sprite layer or the DMA takes -> True (taken)."""
    lo = port & 0xFF
    if port == 0x303B or lo in (0x57, 0x5B):
        if 'sprites' not in st:
            st['sprites'], st['_nrpos'] = Sprites(), 0
        sync_nr(st)
        st['sprites'].port(port, value)
        return True
    if lo in (0x6B, 0x0B) and mem is not None:
        if st.get('dma') is None:
            from .dma import DMA
            st['dma'] = DMA(lambda a: mem()[a], lambda a, v: mem().__setitem__(a, v),
                            lambda p, v: sprite_write(st, p, v, mem) or None)
        try:
            st['dma'].feed(value)
        except Exception as e:          # noqa: BLE001 - a DMA program the model cannot run: said, never a crash
            st.setdefault('dma_bad', str(e))
        return True
    return False


class KeyPorts:
    """The original's ports: keys (pacerun.Ports) over its 128K paging; every read logged for the build."""

    def __init__(self, side, keys, sched, inner=None):
        from . import pacerun
        self.side, self.sched = side, sched
        self.keys = pacerun.Ports(inner, keys, lambda: side.cyc % FRAME_T, mem=side.mem)
        self.log = []

    def read_port(self, regs, port):
        v = self.keys.read_port(regs, port)
        self.log.append((port, v, self.side.span))         # span: read inside a hooked routine (the build may not)
        return v

    def write_port(self, regs, port, value, *x):
        return self.keys.write_port(regs, port, value, *x)


class BuildPorts:
    """The build's ports: game code reads the original's values in order; hook code reads the Next model; sprite ports and
    every write go to the sprite model and the Next model."""

    def __init__(self, side, inner):
        self.side, self.inner, self.feed, self.bad, self.done = side, inner, [], [], False

    def read_port(self, regs, port):
        s, feed = self.side, self.feed
        if s.span:                                   # inside a hooked routine: the original's value when it read one here
            if feed and feed[0][2] and feed[0][0] & 0xFF == port & 0xFF:
                return feed.pop(0)[1]
        elif s.game(s.cur[0]):
            while feed and feed[0][2]:
                feed.pop(0)                          # read inside a hooked routine the build replaced
            if not feed:
                if self.done:
                    return 0xFF
                self.bad.append('the build\'s game code read port 0x%04X more often than the original' % port)
                return 0xFF
            p, v, _ = feed.pop(0)
            if p & 0xFF != port & 0xFF and not self.bad:
                self.bad.append('the build\'s game code read port 0x%04X where the original read 0x%04X' % (port, p))
            return v
        if port & 0xFF == 0xFE or port & 0xFF == 0x1F:
            return 0xFF                              # hook code reading keys: none held
        return self.inner.read_port(regs, port) if self.inner is not None else 0xFF

    def write_port(self, regs, port, value, *x):
        s = self.side
        if sprite_write(s.st, port, value, lambda: s.mem):
            return None
        if self.inner is not None:
            return self.inner.write_port(regs, port, value, *x)


class FlatPorts:
    """A flat build's Next model (the selfcheck's synthetic builds): NEXTREG through 0x243B / 0x253B."""

    def __init__(self, st):
        self.st = st

    def read_port(self, regs, port):
        if port == 0x253B:
            return self.st['nr'].get(self.st['sel'], 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        st = self.st
        st['ports'][port] = value
        if port == 0x243B:
            st['sel'] = value
        elif port == 0x253B:
            st['nr'][st['sel']] = value
            st['nrlog'].append((st['sel'], value))


# ------------------------------------------------------------------ making the sides

def original(z80):
    from skoolkit.simulator import Simulator
    from . import pacerun
    o, snap = pacerun.original_sim(z80, allow128=True)
    if isinstance(o.memory, list):
        mem = tap_class(list)(o.memory)
        sim = Simulator(mem, {})
        sim.registers[:] = list(o.registers)
    else:
        sim = o
        sim.memory.__class__ = tap_class(type(sim.memory))
    side = Side(sim)
    side.cyc = snap.tstates % FRAME_T
    side.inner = sim.tracer if not isinstance(o.memory, list) else None
    return side, snap


def build_side(nex, snap):
    """The .nex booted to the snapshot's PC (as pacerun.converted_sim), the sprite layer and DMA modelled from the first
    instruction of the start-up code (pattern uploads happen there)."""
    from . import nextboot, pacerun, z80n
    made, base, ports = [], nextboot._rw_simulator, nextboot.NextPorts

    def capture():
        cls = base()

        class Kept(cls):
            def __init__(self, *a, **k):
                cls.__init__(self, *a, **k)
                made.append(self)
        return Kept

    class SpritePorts(ports):
        def write_port(self, regs, port, value, *x):
            if sprite_write(self.st, port, value, lambda: made[-1].memory):
                return None
            return ports.write_port(self, regs, port, value, *x)
    nextboot._rw_simulator, nextboot.NextPorts = capture, SpritePorts
    try:
        st = nextboot.boot(nex, nextboot.own_start(nex, snap.pc), sysrom=nextboot.system_rom3()[0], nexload=True,
                           after=nextboot._tail_addr(nex))
    finally:
        nextboot._rw_simulator, nextboot.NextPorts = base, ports
    sim = made[-1]
    keep = (sim.after_ED[0x91], sim.after_ED[0x92])
    z80n.install(sim, None, strict=False)
    sim.after_ED[0x91], sim.after_ED[0x92] = keep
    if 'pages' not in st:
        raise ValueError('nextboot.boot keeps no pages')
    st.setdefault('sprites', Sprites())
    sync_nr(st)
    side = Side(sim, st, build=True, hook_code=pacerun.default_hook_code())
    side.ports = BuildPorts(side, sim.tracer)
    sim.set_tracer(side.ports)
    side.cyc = snap.tstates % FRAME_T
    side.rom_writes = pacerun.watch_rom(sim, st)
    return side


MEET_STEPS = 3_000_000      # build instructions from its start-up hand-off to its first game instruction
MEET_FRAMES = 3000          # original frames to reach that instruction
MEET_TAP = (50, 25, 4, 'SPACE')   # a key wait on the way (BASIC's PAUSE 0, a press-a-key loop): from frame 50, every 25, 4 held
_Start = collections.namedtuple('_Start', 'pc tstates')


def _advance(side, until, steps=None, frames=None, keys=None):
    """Run one side on its own clock (an interrupt each FRAME_T T when enabled, a HALT sleeps to it) until until(pc).
    keys: (pacerun.Ports, frame -> keys held). -> True when reached."""
    R, mem, ops = side.R, side.mem, side.sim.opcodes
    n = f = 0
    while not until(R[24]):
        if (steps is not None and n >= steps) or (frames is not None and f >= frames):
            return False
        pc = R[24]
        if mem[pc] == 0x76 and R[26]:
            side.cyc = side.next_int
            R[24] = (pc + 1) % 65536
        else:
            t0 = R[25]
            ops[mem[pc]]()
            side.cyc += R[25] - t0
        n += 1
        if side.cyc >= side.next_int:
            side.next_int += FRAME_T
            f += 1
            if keys is not None:
                keys[0].hold(keys[1](f))
            if R[26]:
                take_int(R, mem)
    return True


def meet(o, b, again=None, steps=MEET_STEPS, frames=MEET_FRAMES):
    """Both sides at one game instruction, for a build whose start-up does not hand over at the snapshot's PC (its
    resume code enters the game elsewhere: the snapshot waits in the ROM's PAUSE or its interrupt routine, or is still
    unpacking the game the build holds unpacked). The build runs from its hand-off, each game-memory address it reaches
    kept with its 4 code bytes, until one whose bytes are the original's already; the original then runs (MEET_TAP
    pressing a key) to the first of those addresses that holds the same bytes, and the build, again() if it went past,
    to its first arrival there. -> (build side, address, original frames run)."""
    from . import pacerun
    first = {}

    def visit(pc):
        if pc >= GAME and pc not in first:
            first[pc] = code = bytes(b.peek(pc + i) for i in range(4))
            return all(o.peek(pc + i) == code[i] for i in range(4))
        return False
    b.game = lambda pc: False                    # BuildPorts: no game point yet, every read from the Next model
    hand = b.R[24]
    _advance(b, visit, steps=steps)
    if not first:
        raise RuntimeError('start not met: the build ran %d instructions from its hand-off 0x%04X, none in game memory'
                           % (steps, hand))
    start, every, held, key = MEET_TAP
    ports = pacerun.Ports(getattr(o, 'inner', None), [], lambda: o.cyc % FRAME_T, mem=o.mem)
    o.sim.set_tracer(ports)
    f0 = o.next_int
    same = lambda pc: pc in first and all(o.peek(pc + i) == first[pc][i] for i in range(4))   # noqa: E731
    if not _advance(o, same, frames=frames,
                    keys=(ports, lambda f: [key] if f >= start and (f - start) % every < held else [])):
        raise RuntimeError('start not met: the original reached none of the %d game addresses the build ran from its '
                           'hand-off 0x%04X in %d frames' % (len(first), hand, frames))
    at = o.R[24]
    if b.R[24] != at:
        if again is None:
            raise RuntimeError('start not met: the build went past 0x%04X' % at)
        b = again()
        b.game = lambda pc: False
        if not _advance(b, lambda pc: pc == at, steps=steps):
            raise RuntimeError('start not met: the build did not come back to 0x%04X' % at)
    b.cyc, b.next_int = o.cyc, o.next_int
    return b, at, (o.next_int - f0) // FRAME_T


def start_snapshots(z80, nex, pc):
    """Snapshots beside the build or the original whose PC is the build's start: the derived start an engine converts
    (NAME_start.z80, NAME_entry.z80, an RZX start) instead of the record's snapshot."""
    import glob
    from . import z80tonex as zt
    out = []
    for d in sorted({os.path.dirname(os.path.abspath(nex)), os.path.dirname(os.path.abspath(z80))}):
        for z in sorted(glob.glob(os.path.join(d, '*.z80'))):
            if os.path.abspath(z) == os.path.abspath(z80) or z in out:
                continue
            try:
                if zt.Z80Snapshot(z).pc == pc:
                    out.append(z)
            except Exception:           # noqa: BLE001 - a file that is not a snapshot is not one
                continue
    return out


def start_sides(z80, nex, cache=None):
    """The two sides at the same game state. A build that hands over at the snapshot's PC: booted to it. Else the build's
    own start snapshot beside it (start_snapshots; several: the most like the booted build), else meet(). cache (a dict
    kept across calls: pick_start's trials): a met start is made once. -> (original, build, note or None)."""
    from . import nextboot
    if cache and 'o' in cache:
        o, _ = original(cache['z80'])
        b = build_side(nex, _Start(cache['hand'], 0))
        o.restore(cache['o'])
        b.restore(cache['b'])
        return o, b, cache['note']
    o, snap = original(z80)
    try:
        hand = nextboot.tail_of(nex)[0]
    except ValueError:
        hand = None
    if hand is None or hand == snap.pc:
        return o, build_side(nex, snap), None
    cands = start_snapshots(z80, nex, hand)
    if cands:
        b = build_side(nex, _Start(hand, snap.tstates))
        if len(cands) > 1:
            from . import z80tonex as zt
            near = lambda z: sum(zt.Z80Snapshot(z).read(a) == b.peek(a) for a in range(SCREEN_END, 0x10000))   # noqa: E731
            cands.sort(key=near, reverse=True)
        given = snap.pc
        o, snap = original(cands[0])
        return o, build_side(nex, snap), 'original from %s (its PC 0x%04X is the build\'s start; the given snapshot\'s is ' \
            '0x%04X)' % (os.path.basename(cands[0]), hand, given)
    again = lambda: build_side(nex, _Start(hand, snap.tstates))        # noqa: E731
    b, at, frames = meet(o, again(), again)
    note = 'met at 0x%04X: the build hands over at 0x%04X, the snapshot is at 0x%04X; the original ran %d frame(s) to it' % (
        at, hand, snap.pc, frames)
    if cache is not None:
        cache.update(z80=z80, hand=hand, o=o.save(), b=b.save(), note=note)
    return o, b, note


def flat_build(mem):
    """A build whose hooks live in a plain 48K memory image (the selfcheck): z80n with a NEXTREG model, sprite ports."""
    from skoolkit.simulator import Simulator
    from . import z80n
    st = {'nr': {}, 'ports': {}, 'nrlog': [], 'sel': 0, 'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]}
    sim = Simulator(tap_class(list)(mem), {})

    def nextreg(reg, v):
        st['nr'][reg] = v
        st['nrlog'].append((reg, v))
    z80n.install(sim, nextreg, strict=False)
    side = Side(sim, st, build=True, flat=True)
    side.ports = BuildPorts(side, FlatPorts(st))
    sim.set_tracer(side.ports)
    return side


def own_bytes(o, b, gap=4):
    """The build's own bytes in game memory: those that differ at the start, and the CALL or JP opcode in front of a changed
    address (a hook put in a CALL's place keeps the opcode byte: without it the site is never seen as one).
    -> (set below 0xC000, {bank: set of 0xC000+})"""
    lo, hi = set(), collections.defaultdict(set)

    def fill(diff, out, op):
        for a in diff:
            if a - 1 not in out and op(a - 1) in (0xCD, 0xC3):
                out.add(a - 1)
        for a, c in zip(diff, diff[1:] + [None]):
            out.add(a)
            if c is not None and c - a <= gap:
                out.update(range(a, c))
    top = 0xC000 if (o.is128 and not b.flat) else 0x10000
    fill([a for a in range(SCREEN_END, top) if o.peek(a) != b.peek(a)], lo, o.peek)
    if top == 0xC000:
        pages = b.st['pages']
        for k in range(8):
            ob = o.mem.banks[k]
            p0, p1 = pages.get(2 * k, bytes(8192)), pages.get(2 * k + 1, bytes(8192))
            d = [i for i in range(16384) if ob[i] != (p0[i] if i < 8192 else p1[i - 8192])]
            fill([0xC000 + i for i in d], hi[k], lambda a: ob[a - 0xC000] if a >= 0xC000 else None)
    return lo, dict(hi)


# ------------------------------------------------------------------ the lockstep

def left(sp0, sp):
    """The routine entered with SP = sp0 is over: SP above it (its caller's return), or far below: sp0 was no stack but a graphics
    pointer (a plotter that POPs its picture), and the game's own stack is back."""
    return sp > sp0 or sp0 - sp > FAR_SP


def _skey(k):
    """Sort key of a site (bank or None, address): 48K and 128K-high sites mix."""
    return (-1 if k[0] is None else k[0], k[1])


class Run:
    """The original, the build and what they share: own bytes, sites, audit."""
    begin = None                      # the original's RAM where a run of the build starts
    alone = None                      # a byte for each of it: 0 where the original never changes it in this run (None: take all of it over)
    kept = {}                         # {address: the build's byte there}: what it wrote where the original writes nothing

    def __init__(self, o, b, sched=None, start_keys=None):
        self.o, self.b = o, b
        self.sched = sched or [(0, None, [])]
        self.own_lo, self.own_hi = own_bytes(o, b)
        self.executed = set()
        self.sites = set()            # instruction starts the original runs at own bytes
        self.audit = collections.defaultdict(lambda: {'reads': set(), 'regs': collections.defaultdict(set), 'arrivals': 0,
                                                      'values': collections.defaultdict(set), 'returns': 0, 'no_return': 0})
        self.o.ports = KeyPorts(o, self.held(0), self.sched, getattr(o, 'inner', None))
        o.sim.set_tracer(o.ports)
        o.trace_on()
        b.game = self.game_b
        self.stats = collections.Counter()

    def moved(self, up, hl, de, bc):
        """The original moves a block (LDIR / LDDR of 1K or more: a game that moves itself after loading): the build's own
        bytes in it are its own at the new place too (the build moves them the same way), so the lockstep keeps them."""
        if bc < 1024:
            return
        lo, hi = (hl, hl + bc) if up else (hl - bc + 1, hl + 1)
        d = de - hl
        new = {a + d for a in self.own_lo if lo <= a < hi and GAME <= a + d < 0x10000}
        if new - self.own_lo:
            self.own_lo |= new
            self.stats['moved own bytes'] += len(new)

    def held(self, f):
        return sorted({k for a, c, ks in self.sched if a <= f and (c is None or f <= c) for k in ks})

    def own(self, side, a):
        if a < GAME:
            return False
        if a >= 0xC000 and self.own_hi:
            return a in self.own_hi.get(side.bank(), ())
        return a in self.own_lo

    def site(self, side, pc):
        return self.own(side, pc) and (side.bank() if pc >= 0xC000 and self.own_hi else None, pc) in self.sites

    def over(self, span, R):
        """The build's hooked routine (span: site, SP at it, count) is over."""
        return left(span[1], R[12])

    def game_b(self, pc):
        b = self.b
        if pc < GAME:
            return not (b.hook_code and b.hook_code(pc, b.st))
        if b.own_page and not b.own_page(pc):            # a page of the build's own over game memory (pacerun.run: the same test)
            return False
        return not self.own(b, pc) or (b.bank() if pc >= 0xC000 and self.own_hi else None, pc) in self.sites

    # --- the original
    def run_orig(self, frames, log, saves=None, plan=None, keys=True, frame0=0, audit=True):
        """Run the original `frames` display frames; append each frame's entry to log. saves: {(site, arrival): state} filled
        at the end of each frame in plan (a set of frame numbers: the state the variations start from)."""
        o, R, mem, ops = self.o, self.o.R, self.o.mem, self.o.sim.opcodes
        ports = o.ports
        o.span = False
        self.begin = o.ram()[0]
        hits, spans, n, frame = {}, [], 0, 0
        ihits, wcut = {}, False         # arrivals at game addresses inside spans; a span cut at SPAN_LIMIT this window
        due, capture, entry = False, None, None
        arrivals = collections.Counter()
        ports.log = []
        win_sites, win_n, rlog = set(), 0, []
        prev = R[24]
        while True:
            pc = R[24]
            if capture is not None and ((pc == capture[0] and R[12] == capture[1]) or n - capture[2] > ISR_LIMIT):
                entry['scr'] = o.screen()
                capture = None
                if saves is not None and (plan is None or entry['frame'] in plan):
                    saves[entry['frame']] = o.save()
                if frame >= frames:
                    break
            if due and not spans and capture is None:
                # after a cut the point counts every arrival (inside spans too): (pc, 0) would be any pass of the loop
                pt = (pc, hits.get(pc, 0) + ihits.get(pc, 0)) if wcut else (pc, hits.get(pc, 0))
                entry = {'pt': pt, 'cut': wcut, 'ports': ports.log, 'sites': sorted(win_sites, key=_skey), 'n': win_n,
                         'int': bool(R[26]), 'frame': frame0 + frame, 'r': rlog, 'state': (o.ram(), list(R))}
                log.append(entry)
                ports.log, hits, win_sites, win_n, rlog = [], {}, set(), 0, []
                ihits, wcut = {}, False
                due = False
                frame += 1
                if keys:
                    ports.keys.hold(self.held(frame0 + frame))
                if R[26]:
                    capture = (pc, R[12], n)
                    take_int(R, mem)
                    continue
                entry['scr'] = o.screen()
                if saves is not None and (plan is None or entry['frame'] in plan):
                    saves[entry['frame']] = o.save()
                if frame >= frames:
                    break
            if not spans:
                hits[pc] = hits.get(pc, 0) + 1
            elif not self.own(o, pc):
                ihits[pc] = ihits.get(pc, 0) + 1
            if audit:
                self.executed.add(pc)
            bank = o.bank() if pc >= 0xC000 and self.own_hi else None
            if not spans and self.own(o, pc):
                key = (bank, pc)
                self.sites.add(key)
                a = self.audit[key]
                if audit:
                    a['arrivals'] += 1
                arrivals[key] += 1
                win_sites.add(key)
                spans.append([key, R[12], n])
                o.span = True
                if audit:
                    for i, nm in enumerate('ABCDEHL'):
                        a['regs'][nm].add(R[(0, 2, 3, 4, 5, 6, 7)[i]])
                    o.reading = set()
            o.cur[0] = pc
            op = mem[pc]
            if op == 0xED and mem[(pc + 1) % 65536] == 0x5F:
                rlog.append(R[15])                  # LD A,R: the build's game code gets the same value
            if op == 0xED and mem[(pc + 1) % 65536] in (0xB0, 0xB8) and pc != prev and not self.own_hi:
                self.moved(mem[(pc + 1) % 65536] == 0xB0, R[6] << 8 | R[7], R[4] << 8 | R[5], R[2] << 8 | R[3])
            if op == 0x76 and R[26]:
                o.cyc = o.next_int
                R[24] = (pc + 1) % 65536
            else:
                t0 = R[25]
                ops[mem[pc]]()
                o.cyc += R[25] - t0
            n += 1
            win_n += 1
            prev = pc
            if spans and (left(spans[-1][1], R[12]) or n - spans[-1][2] > SPAN_LIMIT):
                key, sp0, n0 = spans.pop()
                o.span = False
                if not left(sp0, R[12]):
                    wcut = True
                a = self.audit[key]
                if audit:
                    a['returns' if left(sp0, R[12]) else 'no_return'] += 1
                if audit and o.reading is not None:
                    rd = {x for x in o.reading if x >= SCREEN_END and not sp0 - 64 <= x < sp0 + 16}
                    a['reads'] |= rd
                    for x in rd:
                        if len(a['values'][x]) < 64:
                            a['values'][x].add(mem[x])
                    o.watch |= rd
                o.reading = None
            if o.cyc >= o.next_int:
                o.next_int += FRAME_T
                due = True
        del prev
        return frame

    # --- the build, locked to the original's log
    def left_alone(self, log):
        """Where the original keeps its byte from the start of the run to its end -> self.alone"""
        if self.begin is None:
            return None
        was, seen = int.from_bytes(self.begin, 'little'), 0
        for e in log:
            seen |= int.from_bytes(e['state'][0][0], 'little') ^ was
        return seen.to_bytes(len(self.begin), 'little')

    def sync(self, state, regs=False):
        """Make the build's game memory the original's at a game point (own bytes and the screens kept). What hook code wrote where the
        original changes nothing in the whole run (self.alone) stays, as on the machine: a table a hook keeps in memory the game does not use
        (which sprites are on). Taken over at every step, such a table forgets its sprites, and a good build is told of sprites left on.
        A 16-bit value stays whole or not at all (a return address of the hooks' with one byte of the original's goes astray); a window the
        build could not follow (regs) names no new places: a hook run on the wrong registers writes anywhere.
        -> addresses that differed (the hooks left game memory unlike the original's: the game would run on differently); one that stays
        is named again only when the build wrote it again."""
        b, (ram, o7), R = self.b, state[0], state[1]
        alone, kept, mine, mate, diff = self.alone, self.kept, b.mine, b.mate, []
        b.hook = False
        if not regs:
            mine |= b.fresh
        b.fresh.clear()
        if alone is None:
            self.begin = ram                 # a run starts here
        if o7 is None:
            if b.flat or not self.own_hi:
                cur = bytes(b.peek(a) for a in range(SCREEN_END, 0x10000))
                for i, (x, y) in enumerate(zip(cur, ram)):
                    if x != y and SCREEN_END + i not in self.own_lo:
                        if alone is not None and SCREEN_END + i in mine and not alone[i] and not alone[i + mate.get(SCREEN_END + i, 0)]:
                            if kept.get(SCREEN_END + i) == x:
                                continue
                            kept[SCREEN_END + i] = x
                        else:
                            b.poke(SCREEN_END + i, y)
                        diff.append(SCREEN_END + i)
        else:
            pages = b.st['pages']
            for k in range(8):
                src = ram[k * 16384:(k + 1) * 16384]
                base = {5: 0x4000, 2: 0x8000}.get(k)
                own = self.own_hi.get(k, set())
                for h in (0, 1):
                    pg = pages.get(2 * k + h)
                    if pg is None:
                        continue
                    part = src[h * 8192:(h + 1) * 8192]
                    if bytes(pg) == part:
                        continue
                    for i, (x, y) in enumerate(zip(pg, part)):
                        if x == y:
                            continue
                        off = h * 8192 + i
                        if k in (5, 7) and off < 6912:
                            continue
                        addr = base + off if base is not None else 0xC000 + off
                        if (addr in self.own_lo) if base is not None else (addr in own):
                            continue
                        a = addr if base is not None else (k, addr)
                        if alone is not None and a in mine and not alone[k * 16384 + off] and not alone[k * 16384 + off + mate.get(a, 0)]:
                            if kept.get(a) == x:
                                continue
                            kept[a] = x
                        else:
                            pg[i] = y
                        diff.append(a)
        if regs:
            for i in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 16, 17, 18, 19, 20, 21, 22, 23, 24, 26, 27):
                b.R[i] = R[i]
            b.R[28] = 0
            if o7 is not None and not b.flat:
                b.st['p7ffd'] = o7
                b.st['shadow'] = bool(o7 & 8)      # the original's 7FFD bit 3 decides the shown screen
                bk = o7 & 7
                b.st['mmu'][6:8] = [2 * bk, 2 * bk + 1]
        sp = R[12]
        return [a for a in diff if not (isinstance(a, int) and sp - 256 <= a < sp)]     # below the stack: scratch

    def run_build(self, log, saves=None, want=(), on_frame=None, info=None):
        """Run the build through the original's entries: the same game points, the same port and LD A,R values, interrupts
        taken there only. At each game point the build's game memory is made the original's again (sync(); what differed is
        counted in info['state']); a window the build cannot follow is re-synced from the original's registers too and
        counted in info['lost'] (its picture not compared), the second in a row from all its memory.
        on_frame(entry, picture) where the original's was read."""
        b, R, mem, ops = self.b, self.b.R, self.b.mem, self.b.sim.opcodes
        bp = b.ports
        b.span = False
        info = info if info is not None else {}
        info.setdefault('state', collections.Counter())
        info.setdefault('lost', [])
        arrivals = collections.Counter()
        spans, n, w, k = [], 0, 0, 0
        gn, ihits = 0, {}               # game instructions run (the span cap counts these: hook code is extra); in-span arrivals
        info.setdefault('cut', 0)
        capture = None
        if not log:
            return None
        self.alone, self.kept = self.left_alone(log), {}
        alone = self.alone
        b.note_hooks(log[0]['state'][0][1] is not None)
        tp, th = log[0]['pt']
        hits, limit = {}, log[0]['n'] * WINDOW_LIMIT + SLACK
        bp.feed, bp.bad, bp.done = list(log[0]['ports']), [], False
        rfeed = list(log[0].get('r', ()))
        lost = None
        while True:
            pc = R[24]
            if capture is not None and ((pc == capture[0] and R[12] == capture[1]) or n - capture[2] > ISR_LIMIT):
                if on_frame is not None and not capture[4]:
                    on_frame(log[capture[3]], b.picture())
                if saves is not None and log[capture[3]]['frame'] in want and not capture[4]:
                    saves[log[capture[3]]['frame']] = b.save()
                capture = None
                if k >= len(log):
                    return None
            reached = False
            if lost is not None:
                if k >= len(log):
                    return None
                e = log[k]
                if info['lost'] and info['lost'][-1][0] == e['frame'] - 1:
                    self.alone, self.kept = None, {}
                info['lost'].append((e['frame'], lost))
                self.sync(e['state'], regs=True)
                self.alone = alone
                spans, capture = [], None
                b.span = False
                pc, reached = R[24], True
            game = b.game(pc)
            if game or reached:
                h = hits.get(pc, 0)
                cut = k < len(log) and log[k].get('cut')
                at_cut = cut and pc == tp and capture is None and h + ihits.get(pc, 0) == th
                if at_cut:
                    spans, b.span = [], False           # the original's span was cut here: none is open there
                    info['cut'] += 1
                if reached or at_cut or (not cut and pc == tp and h == th and not spans and capture is None and k < len(log)):
                    e = log[k]
                    if not reached and [x for x in bp.feed if not x[2]]:
                        lost = 'the build\'s game code read %d port value(s) fewer than the original' % len(bp.feed)
                        continue
                    was_lost, lost = reached, None
                    for x in self.sync(e['state']):
                        info['state'][x] += 1
                    k += 1
                    if k < len(log):
                        tp, th = log[k]['pt']
                        limit = log[k]['n'] * WINDOW_LIMIT + SLACK
                        bp.feed, rfeed = list(log[k]['ports']), list(log[k].get('r', ()))
                    else:
                        tp, th = -1, -1
                        bp.feed, bp.done, rfeed = [], True, []
                    hits, w, ihits = {}, 0, {}
                    if e['int']:
                        if not R[26]:
                            lost = 'interrupts off in the build at the original\'s interrupt'
                            continue
                        capture = (pc, R[12], n, k - 1, was_lost)
                        take_int(R, mem)
                        continue
                    if on_frame is not None and not was_lost:
                        on_frame(e, b.picture())
                    if saves is not None and e['frame'] in want and not was_lost:
                        saves[e['frame']] = b.save()
                    if k >= len(log):
                        return None
                    continue
                if not spans:
                    hits[pc] = h + 1
                elif not self.own(b, pc):
                    ihits[pc] = ihits.get(pc, 0) + 1
                if not spans and self.own(b, pc):
                    key = (b.bank() if pc >= 0xC000 and self.own_hi else None, pc)
                    if key in self.sites:
                        arrivals[key] += 1
                        spans.append([key, R[12], gn])
                        b.span = True
                if rfeed and mem[pc] == 0xED and mem[(pc + 1) % 65536] == 0x5F:
                    R[15] = rfeed.pop(0)
            b.cur[0], b.hook = pc, not game
            op = mem[pc]
            if op == 0x76 and R[26]:
                R[24] = (pc + 1) % 65536
            else:
                ops[op]()
            n += 1
            w += 1
            if game:
                gn += 1
            if spans and (self.over(spans[-1], R) or gn - spans[-1][2] > SPAN_LIMIT):
                spans.pop()
                b.span = False
            if bp.bad:
                lost, bp.bad = bp.bad[0], []
            elif w > limit and capture is None:
                lost = 'never reached the original\'s game point 0x%04X (run %d times before) within %d instructions' % (tp, th, limit)


# ------------------------------------------------------------------ comparing pictures

def ink(scr):
    """Visible ink of each screen byte (0 where the cell's ink equals its paper)."""
    out = bytearray(6144)
    for i in range(6144):
        v = scr[i]
        if v:
            a = scr[6144 + ((i >> 8) & 0x18 | (i >> 5) & 7) * 32 + (i & 31)]
            if (a ^ (a >> 3)) & 7:
                out[i] = v
    return out


def pixels(buf):
    """{(x, y)} of set bits of a 6144-byte bitmap in screen order."""
    out = set()
    for i, v in enumerate(buf):
        if v:
            y = (i >> 8) & 7 | (i >> 2) & 0x38 | (i >> 5) & 0xC0
            x = (i & 31) * 8
            for k in range(8):
                if v & (0x80 >> k):
                    out.add((x + k, y))
    return out


def groups(pts):
    pts, out = set(pts), []
    while pts:
        p = pts.pop()
        g, todo = [p], [p]
        while todo:
            x, y = todo.pop()
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    q = (x + dx, y + dy)
                    if q in pts:
                        pts.discard(q)
                        g.append(q)
                        todo.append(q)
        out.append(g)
    return out


def box(g):
    xs, ys = [p[0] for p in g], [p[1] for p in g]
    return min(xs), min(ys), max(xs), max(ys)


SHAPED = 2.5                 # ink under a figure this many times as dense as just round it has the figure's shape


def still_drawn(gs, opx):
    """A sprite figure gs over pixels the two screens agree in: is the original's figure there (opx: the original's ink), and not
    background under a box or a figure the game no longer draws? Ink under it, and either a clean ring round its box, or ink that
    follows its shape: much denser inside than in the 2 pixels round its edge (scenery beside a figure inks the ring round the box;
    background under a ghost runs on across the sprite's edge, so it is as dense outside as in)."""
    x0, y0, x1, y1 = box(gs)
    inside = sum(1 for p in gs if p in opx) / len(gs)
    if inside < 0.15:
        return False
    ring = [(x, y) for x in range(x0 - 4, x1 + 5) for y in range(y0 - 4, y1 + 5)
            if (x, y) not in gs and 0 <= x < 256 and 0 <= y < 192 and not (x0 <= x <= x1 and y0 <= y <= y1)]
    if sum(1 for p in ring if p in opx) <= 0.2 * max(len(ring), 1):
        return True
    band = {(x + i, y + j) for x, y in gs for i in range(-2, 3) for j in range(-2, 3)}
    band = [(x, y) for x, y in band - set(gs) if 0 <= x < 256 and 0 <= y < 192]
    return inside >= SHAPED * sum(1 for p in band if p in opx) / max(len(band), 1)


def ghost_check():
    """Planted both ways, a 16 x 16 figure: kept - its shape on the ULA alone, and beside a wall of rock; a ghost - over nothing,
    over a solid box, over dense texture, over a checker and over sparse lines. -> list of failures"""
    shape = {(x, y) for y in range(96, 112) for x in range(100, 116) if abs(x - 107.5) + abs(y - 103.5) <= 9}
    figure = {p for p in shape if abs(p[0] - 107.5) + abs(p[1] - 103.5) <= 8}
    area = [(x, y) for y in range(80, 128) for x in range(84, 132)]
    wall = {(x, y) for x, y in area if (x >= 116 or y < 94) and (x + 2 * y) % 5 < 3}      # rock to the right and above
    cases = (('alone', figure, True), ('beside a wall', figure | wall, True), ('nothing under it', set(), False),
             ('a wall beside, no figure', wall, False), ('a solid box', set(area), False),
             ('dense texture', {p for p in area if (p[0] + 2 * p[1]) % 5 < 2}, False),
             ('a checker', {p for p in area if not (p[0] + p[1]) & 1}, False),
             ('sparse lines', {p for p in area if not p[1] % 4}, False))
    return ['hookdiff ghost: %s, taken for %s' % (what, 'a ghost' if want else 'a figure still drawn')
            for what, ink_, want in cases if still_drawn(shape, ink_) is not want]


def kept_check():
    """sync() on an empty memory. What hook code wrote stays: a byte, a word. What does not: a word with one byte the original writes, what a
    window that went astray wrote in a new place, the game's own write. -> list of failures"""
    o, b = flat_original([0] * 0x10000), flat_build([0] * 0x10000)
    run = Run(o, b)
    run.begin = o.ram()[0]
    run.alone = run.left_alone([{'state': ((run.begin[:0x7110 - SCREEN_END] + b'\1' + run.begin[0x7111 - SCREEN_END:], None), None)}])
    b.note_hooks(False)
    for regs, writes in ((False, ((True, 0x7100), (True, 0x7110, 0x7111), (True, 0x7120, 0x7121), (False, 0x7130))), (True, ((True, 0x7140),))):
        for hook, *cells in writes:                 # one instruction each
            b.hook, b.R[25] = hook, b.R[25] + 4
            for a in cells:
                b.mem[a] = 9
        run.sync(((run.begin, None), list(b.R)), regs=regs)
    got = [a for a in range(0x7100, 0x7150) if b.peek(a)]
    return [] if got == [0x7100, 0x7120, 0x7121] else ['hookdiff sync: the build kept %s, wanted 0x7100, 0x7120, 0x7121' % ', '.join(map(hex, got))]


def compare(o_scr, b_scr, layer):
    """The two-way figure presence test of one frame. layer: {(x, y): sprite} (opaque sprite pixels). -> [finding dict]"""
    oi, bi = ink(o_scr), ink(b_scr)
    xd = bytearray(a ^ b for a, b in zip(oi, bi))
    diff = pixels(xd) if any(xd) else set()
    spr = set(layer or ())
    out = []
    if diff:
        opx = pixels(oi) if diff - spr else None
        for g in groups(diff - spr):
            if len(g) < MIN_BLOB:
                continue
            no = sum(1 for p in g if p in opx)
            out.append({'kind': 'missing' if no * 2 >= len(g) else 'left over', 'px': len(g), 'box': box(g)})
    for x in out:
        x0, y0, x1, y1 = x['box']
        x['major'] = x1 - x0 >= 3 and y1 - y0 >= 3 and x['px'] >= MIN_MAJOR
        if x['kind'] == 'missing' and spr and x['major']:
            near = sum(1 for p in spr if x0 - NEAR <= p[0] <= x1 + NEAR and y0 - NEAR <= p[1] <= y1 + NEAR)
            if near * 2 >= x['px']:
                x['kind'], x['major'] = 'offset', False      # a figure is shown there, a few pixels off: placement, not presence
    if spr:
        opx = None
        figs = groups(spr) if len(spr) < 40000 else [list(spr)]
        for g in figs:
            if len(g) < MIN_FIGURE:
                continue
            gs = set(g)
            hit = gs & diff
            x0, y0, x1, y1 = box(g)
            if not hit:
                if opx is None:
                    opx = pixels(oi)
                if not still_drawn(gs, opx):
                    out.append({'kind': 'ghost', 'px': len(g), 'box': (x0, y0, x1, y1), 'major': True})
                continue
            under = [p for p in diff if x0 <= p[0] <= x1 and y0 <= p[1] <= y1]
            if len(under) < MIN_BLOB:
                continue
            cov = sum(1 for p in under if p in gs)
            for name, f in (('vertical', lambda x, y: (x, y0 + y1 - y)), ('horizontal', lambda x, y: (x0 + x1 - x, y))):
                cf = sum(1 for p in under if f(*p) in gs)
                if len(under) - cf + 8 <= (len(under) - cov) // 2 and len(under) - cov >= 8:
                    out.append({'kind': 'mirror', 'px': len(under) - cov, 'box': (x0, y0, x1, y1), 'flip': name, 'major': True})
    return out


# ------------------------------------------------------------------ audit + variations

STORES_ABS = {0x32: 1, 0x22: 2}
ED_STORES = {0x43: 2, 0x53: 2, 0x63: 2, 0x73: 2}
IMM16 = (0x01, 0x11, 0x21, 0x31)
INDIRECT_STORES = set(range(0x70, 0x78)) - {0x76} | {0x77, 0x12, 0x02, 0x36}


def ranges(addrs):
    out, s = [], sorted(addrs)
    for a in s:
        if out and a <= out[-1][1] + 1:
            out[-1][1] = a
        else:
            out.append([a, a])
    return [tuple(r) for r in out]


def classify(a):
    """Read addresses of one site -> (tables [(lo, hi)], scalars [addr])."""
    tables, scalars = [], []
    for lo, hi in ranges(a['reads']):
        if hi - lo + 1 >= TABLE_RUN:
            tables.append((lo, hi))
        else:
            scalars += list(range(lo, hi + 1))
    return tables, scalars


def static_writers(peek, targets, tables, executed, lo=SCREEN_END, hi=0x10000):
    """Code locations that write the targets (absolute stores) or point a register into a table with a store after.
    -> ({location: (kind, address)}, {CALL / JP target: [from]})."""
    out, calls = {}, collections.defaultdict(list)
    tset = set(targets)
    for a in range(lo, hi - 3):
        op = peek(a)
        if op in (0xCD, 0xC3) or op & 0xC7 in (0xC4, 0xC2):
            calls[peek(a + 1) | peek(a + 2) << 8].append(a)  # CALL / JP targets (where a routine can be entered) and from where
        if op in STORES_ABS:
            t = peek(a + 1) | peek(a + 2) << 8
            if t in tset or (STORES_ABS[op] == 2 and t + 1 in tset):
                out[a] = ('store', t)
        elif op == 0xED and peek(a + 1) in ED_STORES:
            t = peek(a + 2) | peek(a + 3) << 8
            if t in tset or t + 1 in tset:
                out[a] = ('store', t)
        elif op in (0xDD, 0xFD) and peek(a + 1) == 0x22:
            t = peek(a + 2) | peek(a + 3) << 8
            if t in tset or t + 1 in tset:
                out[a] = ('store', t)
        if op in IMM16 or (op in (0xDD, 0xFD) and peek(a + 1) == 0x21):
            k = 1 if op in IMM16 else 2
            t = peek(a + k) | peek(a + k + 1) << 8
            for tl, th in tables:
                if tl - TABLE_REACH <= t <= th + TABLE_REACH:
                    for d in range(k + 2, 48):
                        c = peek(a + d)
                        if c in INDIRECT_STORES or (c == 0xED and peek(a + d + 1) in (0xA0, 0xA8, 0xB0, 0xB8)):
                            out[a] = ('table', t)
                            break
                    break
    return out, calls


def entry_of(w, calls, executed=()):
    c = [t for t in calls if t <= w <= t + 256 and t >= GAME]
    return max(c) if c else None


ENDS = (0xC9, 0xC3, 0xE9, 0x18)


def enclosing(peek, e, calls, span=32):
    """Entries that run on into e (a guard in front of a routine: LD A,(flag) / RET Z then the body)."""
    return [t for t in calls if e - span <= t < e and t >= GAME and not any(peek(x) in ENDS for x in range(t, e))]


def drivers(peek, e, calls, cap=6):
    """The routines that run writer e in play, from the call graph: e's callers' entries (and of the guards that fall
    into it), then their callers. A caller runs the writer with what the game does round it (the room redrawn after a
    table is turned round, say): a real state where the writer alone may leave a half-drawn one. -> [entry], callers
    that do most of the game's work first, e itself last."""
    seen, out, level = {e}, [], [e]
    for _ in range(2):
        nxt = []
        for x in level:
            for y in [x] + enclosing(peek, x, calls):
                seen.add(y)
                for c in calls.get(y, ()):
                    d = entry_of(c, calls)
                    if d is not None and d not in seen:
                        seen.add(d)
                        nxt.append(d)
        out += sorted(nxt, key=lambda d: -body_calls(peek, d))
        level = nxt
    return [d for d in out if body_calls(peek, d)][:cap - 1] + [e]


def body_calls(peek, d, span=64):
    """CALLs in a routine's straight-line start (to its first RET / JP): how much of the game's own work round the
    writer a driver brings. A wrapper with none (a guard and a JP) adds nothing over the writer itself."""
    n = 0
    for x in range(d, d + span):
        op = peek(x)
        if op in ENDS:
            break
        n += op == 0xCD
    return n


def chain_guards(peek, e, calls):
    """The flags tested in front of writer e and of the guards that fall into it."""
    g = []
    for y in [e] + enclosing(peek, e, calls):
        g += [x for x in guards(peek, y) if x not in g]
    return g


def screen_table(peek, lo, hi):
    """Share of a table's 2-byte entries that are ULA screen addresses (0x4000-0x57FF): a row table."""
    ent = [peek(x) | peek(x + 1) << 8 for x in range(lo, hi, 2)]
    return sum(1 for e in ent if GAME <= e < ATTR) / max(len(ent), 1)


def variants(run, key, a, wr, calls):
    """Input variations for one site, real states and the likeliest first, MAX_VARIANTS at most -> [(name, kind, value)]
    (kind: 'writer' (entry, target), 'table' (lo, hi, how), 'byte' (addr, v), 'reg' (name, v))."""
    peek = run.o.peek
    tables, scalars = classify(a)
    tables = sorted(tables, key=lambda t: (-screen_table(peek, *t), -(t[1] - t[0])))[:4]
    tv = []
    for lo, hi in tables:
        tv.append(('table 0x%04X-0x%04X reversed' % (lo, hi), 'table', (lo, hi, 'reverse')))
    wv, seen = [], set()
    alltab = classify(a)[0]

    def near(t):
        d = [(screen_table(peek, lo, hi), -abs(t - lo)) for lo, hi in alltab if lo - TABLE_REACH <= t <= hi + TABLE_REACH]
        return max(d) if d else (0, -65536)
    rank = sorted(wr.items(), key=lambda kv: (kv[1][0] != 'table', tuple(-x for x in near(kv[1][1])), kv[0] in run.executed, kv[0]))
    for w, (how, t) in rank:
        e = entry_of(w, calls, run.executed)
        if e is not None and e not in seen and len(wv) < 12:
            seen.add(e)
            wv.append(('writer 0x%04X (writes 0x%04X at 0x%04X)' % (e, t, w), 'writer', (e, t)))
    consts = collections.defaultdict(set)
    for w, (how, t) in wr.items():
        if how == 'store' and peek(w) == 0x32:
            for back in range(1, 8):
                if back >= 2 and peek(w - back) == 0x3E:
                    consts[t].add(peek(w - back + 1))
                    break
                if back == 1 and peek(w - 1) == 0xAF:
                    consts[t].add(0)
                    break
    sv = []
    flags = [x for x in scalars if 0 < len(a['values'].get(x, ())) <= 2]
    many = sorted((x for x in scalars if len(a['values'].get(x, ())) > 2), key=lambda x: -len(a['values'][x]))
    for x in flags[:6]:
        v = min(a['values'][x])
        for nm, nv in (('flag toggled', v ^ 1), ('bit 7 toggled', v ^ 0x80)) + tuple(
                ('a stored constant', c) for c in sorted(consts.get(x, ())) if c not in a['values'][x]):
            sv.append(('byte 0x%04X %s (%d)' % (x, nm, nv), 'byte', (x, nv)))
    for x in many[:4]:
        vals = sorted(a['values'][x])
        for nm, nv in (('at the lowest seen', vals[0]), ('at the highest seen', vals[-1]),
                       ('moved by 32', (vals[-1] + 32) & 255), ('moved back by 32', (vals[0] - 32) & 255)):
            sv.append(('byte 0x%04X %s (%d)' % (x, nm, nv), 'byte', (x, nv)))
    rv = []
    for r, vals in sorted(a['regs'].items()):
        if len(vals) >= 3:
            rv.append(('register %s at the lowest seen (%d)' % (r, min(vals)), 'reg', (r, min(vals))))
            rv.append(('register %s at the highest seen (%d)' % (r, max(vals)), 'reg', (r, max(vals))))
    return (wv + tv + sv[:8] + rv[:4])[:MAX_VARIANTS]


REG = {'A': 0, 'B': 2, 'C': 3, 'D': 4, 'E': 5, 'H': 6, 'L': 7}


def delta_of(run, v):
    """The byte changes a variation makes (applied to both sides). Writer: run on the original from the saved state."""
    name, kind, val = v
    o = run.o
    if kind == 'byte':
        return {val[0]: val[1]}, None
    if kind == 'reg':
        return {}, (REG[val[0]], val[1])
    if kind == 'table':
        lo, hi, how = val
        data = [o.peek(x) for x in range(lo, hi + 1)]
        ent = [data[i:i + 2] for i in range(0, len(data) - 1, 2)]
        if how == 'reverse':
            ent = ent[::-1]
        else:
            h = len(ent) // 2
            ent = ent[h:] + ent[:h]
        flat = [b for e in ent for b in e] + data[len(ent) * 2:]
        return {lo + i: b for i, b in enumerate(flat) if b != data[i]}, None
    return 'writer', None


def guards(peek, entry, span=16):
    """The bytes a routine loads (LD A,(nn)) in its first `span` bytes, before a conditional return or jump: its guard
    flags (a writer that runs only when a flag says so)."""
    out, a = [], entry
    while a < entry + span:
        op = peek(a)
        if op == 0x3A:
            out.append(peek(a + 1) | peek(a + 2) << 8)
            a += 3
            continue
        if op & 0xC7 == 0xC0 or op & 0xE7 == 0x20 or op & 0xC7 == 0xC2:
            return out                           # RET cc / JR cc / JP cc: the guard ends here
        a += 1
    return []


def call_writer(side, entry, feed=None):
    """Run a writer routine on one side as a CALL from the current state (the build through its hooks). The original's
    port reads are logged and the build's game code gets them in order. -> True when it returned."""
    R, mem, ops = side.R, side.mem, side.sim.opcodes
    ports = side.ports
    if side.build:
        ports.feed, ports.bad, ports.done = list(feed or ()), [], True
        side.span = False
    else:
        ports.log = []
    sp0, pc0 = R[12], R[24]
    sp = (sp0 - 2) & 0xFFFF
    mem[sp], mem[(sp + 1) & 0xFFFF] = pc0 & 255, pc0 >> 8
    R[12], R[24] = sp, entry
    n = 0
    while not (R[24] == pc0 and R[12] == sp0):
        pc = R[24]
        side.cur[0] = pc
        if mem[pc] == 0x76:
            return False
        ops[mem[pc]]()
        n += 1
        if n > STOP_LIMIT:
            return False
    return True


# ------------------------------------------------------------------ the whole check

def frame_check(results, label):
    def f(entry, pic):
        scr, layer, why = pic
        if why:
            results['not_compared'][why] += 1
            return
        if 'scr' not in entry:
            return
        got = compare(entry['scr'], scr, layer)
        if any(x['px'] >= WHOLE_PX and x['box'] and (x['box'][2] - x['box'][0] + 1) * (x['box'][3] - x['box'][1] + 1) >= 256 * 96
               for x in got):
            results['not_compared']['whole screen differs (another screen or picture shown: not a hook figure)'] += 1
            return
        for x in got:
            x['frame'] = entry['frame']
            x['sites'] = entry.get('sites', [])
            results['found'].append(dict(x, input=label))
            pics = results.setdefault('pics', {})
            k = (label, x['kind'])    # the biggest major difference of each kind and input
            if x.get('major') and (k in pics or len(pics) < 12) and x['px'] > (pics[k][3]['px'] if k in pics else 0):
                pics[k] = (entry['scr'], scr, dict(layer or {}), x)
        results['frames'] += 1
    return f


def write_pictures(res, out):
    """One PNG per first fault of a kind and input: the original | the build (ULA, sprite pixels red) | the difference."""
    from . import looksbs as L
    os.makedirs(out, exist_ok=True)
    done = []
    for i, ((label, kind), (o_scr, b_scr, layer, x)) in enumerate(sorted(res.get('pics', {}).items(), key=lambda kv: str(kv[0]))):
        a, b = L.ula_picture(o_scr), L.ula_picture(b_scr)
        for (px, py) in layer:
            if 0 <= px < 256 and 0 <= py < 192:
                b[(py * 256 + px) * 3:(py * 256 + px) * 3 + 3] = b'\xff\x30\x30'
        d = bytearray(256 * 192 * 3)
        oi, bi = ink(o_scr), ink(b_scr)
        for (px, py) in pixels(bytearray(p ^ q for p, q in zip(oi, bi))):
            d[(py * 256 + px) * 3:(py * 256 + px) * 3 + 3] = b'\xff\xff\x00' if (px, py) not in layer else b'\x30\x80\x30'
        x0, y0, x1, y1 = x['box'] or (0, 0, -1, -1)
        for (px, py) in [(xx, y0) for xx in range(x0, x1 + 1)] + [(xx, y1) for xx in range(x0, x1 + 1)] + \
                [(x0, yy) for yy in range(y0, y1 + 1)] + [(x1, yy) for yy in range(y0, y1 + 1)]:
            if 0 <= px < 256 and 0 <= py < 192:
                d[(py * 256 + px) * 3:(py * 256 + px) * 3 + 3] = b'\x00\xa0\xff'
        row = bytearray()
        for y in range(192):
            for pic in (a, b, d):
                row += pic[y * 768:(y + 1) * 768]
        pic, w, h = L.scaled(row, 2) if False else (row, 768, 192)
        name = os.path.join(out, 'hookdiff_%02d_%s.png' % (i + 1, kind.replace(' ', '_')))
        open(name, 'wb').write(L.png_bytes(pic, w, h))
        done.append((name, label, kind, x.get('frame')))
    return done


def site_name(k):
    bank, pc = k
    return '0x%04X' % pc if bank is None else '0x%04X(bank %d)' % (pc, bank)


def check(o, b, frames=300, sched=None, samples=3, warm=50, fork_frames=FORK_FRAMES, budget=None, progress=None):
    """The whole test on two sides. -> report dict."""
    t0 = time.time()
    run = Run(o, b, sched)
    res = {'frames': 0, 'found': [], 'not_compared': collections.Counter(), 'desync': None, 'sites': {}, 'variants': 0,
           'variant_faults': [], 'unproven': [], 'budget_cut': False, 'diverged': [], 'lost': [], 'state': collections.Counter()}
    warm = min(warm, frames // 3)
    saves = {}
    log = []
    run.run_orig(frames, log, saves=saves, plan=None)
    plan = sample_frames(log, warm, frames - fork_frames - 1, samples)
    saves = {f: saves[f] for f in plan if f in saves}
    if progress:
        progress('original: %d frames, %d site(s), %d sample state(s)' % (len(log), len(run.sites), len(saves)))
    bsaves = {}
    base = {'frames': 0, 'found': [], 'not_compared': collections.Counter()}
    info = {}
    run.run_build(log, bsaves, plan, frame_check(base, 'none'), info)
    res['rom_writes'] = dict(getattr(b, 'rom_writes', None) or {})         # the run itself: the variations' inputs are made up
    res['lost'] = info['lost']
    res['cut'] = info['cut']
    res['state'] = info['state']
    res['desync'] = None
    res['frames'] = base['frames']
    res['found'] = base['found']
    res['not_compared'] = base['not_compared']
    res['pics'] = base.get('pics', {})
    # the audit
    peek = o.peek
    allreads = set()
    tables = []
    for k, a in run.audit.items():
        allreads |= a['reads']
        tables += classify(a)[0]
    wr, calls = static_writers(peek, allreads, tables, run.executed)
    for k in sorted(run.audit, key=lambda k: (k[0] or 0, k[1])):
        a = run.audit[k]
        t, s = classify(a)
        mine = {w: v for w, v in wr.items() if v[1] in a['reads'] or (v[1] + 1) in a['reads'] or
                any(lo - TABLE_REACH <= v[1] <= hi + TABLE_REACH for lo, hi in t)}
        traced = sorted({w for x in a['reads'] for w in o.writers.get(x, ())})
        un = sorted(w for w in mine if w not in run.executed)
        res['sites'][site_name(k)] = {'arrivals': a['arrivals'], 'returns': a['returns'], 'no_return': a['no_return'],
                                      'tables': ['0x%04X-0x%04X' % r for r in t], 'scalars': len(s),
                                      'regs': {r: len(v) for r, v in a['regs'].items()},
                                      'writers_run': ['0x%04X' % w for w in traced][:40],
                                      'writers_static': ['0x%04X' % w for w in sorted(mine)][:40],
                                      'unproven': ['0x%04X' % w for w in un][:40], 'variants': 0, 'faults': 0}
        res['unproven'] += ['%s <- 0x%04X' % (site_name(k), w) for w in un]
    # the variations, the same on both sides from frame points: one list for the whole game (a fork compares whole frames)
    run.calls, run.allreads = calls, allreads
    per = []
    for k in sorted(run.audit, key=lambda k: (k[0] or 0, k[1])):
        a = run.audit[k]
        mine = {w: v for w, v in wr.items() if v[1] in a['reads'] or any(lo - TABLE_REACH <= v[1] <= hi + TABLE_REACH for lo, hi in classify(a)[0])}
        per.append((site_name(k), variants(run, k, a, mine, calls)))
    todo, owner = [], {}
    for i in range(MAX_VARIANTS):
        for sn, vs in per:
            if i < len(vs):
                key = (vs[i][1], vs[i][2])
                owner.setdefault(key, []).append(sn)
                if len(owner[key]) == 1:
                    todo.append(vs[i])
    todo = [v for v in todo if v[1] == 'writer'][:MAX_WRITERS] + [v for v in todo if v[1] != 'writer'][:MAX_INVENTED]
    for f in sorted(saves):
        if f not in bsaves:
            continue
        r0 = fork_run(run, saves[f], bsaves[f], None, fork_frames, f)
        seen = {(x['kind'], tuple(c // 8 for c in x['box'] or ())) for x in r0['found'] if x.get('major')}
        for v in todo:
            if budget and time.time() - t0 > budget:
                res['budget_cut'] = True
                break
            r = fork_run(run, saves[f], bsaves[f], v, fork_frames, f)
            if r is None:
                continue
            res['variants'] += 1
            sites = owner[(v[1], v[2])]
            for sn in sites:
                res['sites'][sn]['variants'] += 1
            if r.get('state'):
                res['diverged'].append({'site': ','.join(sites), 'input': v[0], 'frame': f,
                                        'why': '%d game RAM address(es) unlike the original' % sum(r['state'].values())})
            new = {}
            for x in r['found']:
                q = (x['kind'], tuple(c // 8 for c in x['box'] or ()))
                if x.get('major') and q not in seen:
                    new.setdefault(q, x)
            steady = not r.get('lost')      # the build followed the original's run (game RAM it left unlike is re-synced, listed)
            for x in new.values():
                res['variant_faults'].append(dict(x, site=','.join(sites), sample=f, real=v[1] == 'writer' and steady,
                                                  diverged=not steady))
                for sn in sites:
                    res['sites'][sn]['faults'] += 1
        if res['budget_cut']:
            break
        if progress:
            progress('sample frame %d: %d variation(s) run, %d fault(s) so far, %.0f s' % (f, res['variants'],
                                                                                   len(res['variant_faults']), time.time() - t0))
    res['seconds'] = round(time.time() - t0, 1)
    res['own'] = len(run.own_lo) + sum(len(v) for v in run.own_hi.values()) if isinstance(run.own_hi, dict) else len(run.own_lo)
    res['verdict'] = verdict(res)
    return res


def sample_frames(log, lo, hi, samples, redraw=0.3):
    """Frames the variations start from: the frame before each big redraw (a room or level drawn: a writer applied
    there is drawn by the game's own code, as in play) and `samples` frames spread over the run."""
    out, prev = set(), None
    for e in log:
        scr = e.get('scr')
        if prev is not None and scr is not None and 2 <= e['frame'] - 1 <= hi:
            if sum(1 for x, y in zip(prev[:6144], scr[:6144]) if x != y) > redraw * 6144:
                out.add(e['frame'] - 1)
        prev = scr if scr is not None else prev
    out = set(sorted(out)[:samples])
    step = max(1, (hi - lo) // max(samples, 1))
    return out | {lo + i * step for i in range(samples)}


def drive(run, ostate, bstate, e, t):
    """Run writer e the way the game does, on both sides from the saved pair: each driver from the call graph (callers
    first), as it stands, then with each flag guarding the writer toggled, until one returns having changed the target t.
    A driver whose result changes with the registers it is entered with (a routine handed its input in registers) is
    passed over. The build runs the same driver through its hooks, fed the original's port reads. -> (driver, note) / None (no
    driver changed t) / False (the build did not return)."""
    o, b = run.o, run.b
    peek = o.peek
    gs = chain_guards(peek, e, run.calls)
    look = sorted(run.allreads | {t, t + 1})

    def seen(side):                              # what the hooks read, and the screen (the stack left out)
        return bytes(side.peek(x) for x in look) + side.screen()
    for d in drivers(peek, e, run.calls):
        for g in [None] + gs:
            o.restore(ostate)
            b.restore(bstate)
            if g is not None:
                o.poke(g, o.peek(g) ^ 1)
                b.poke(g, o.peek(g))
            t0 = (o.peek(t), o.peek(t + 1))
            if not call_writer(o, d) or (o.peek(t), o.peek(t + 1)) == t0:
                continue
            after = seen(o)
            o.restore(ostate)
            if g is not None:
                o.poke(g, o.peek(g) ^ 1)
            for i in SCRAMBLE:
                o.R[i] ^= 0xA5
            if not call_writer(o, d) or seen(o) != after:
                break                            # d takes its input in registers: entered here it runs on made-up input
            o.restore(ostate)
            if g is not None:
                o.poke(g, o.peek(g) ^ 1)
            call_writer(o, d)
            if not call_writer(b, d, list(o.ports.log)):
                return False
            return d, '' if g is None else ' (flag 0x%04X toggled)' % g
    return None


def fork_run(run, ostate, bstate, v, frames, f):
    """From a saved pair, apply variation v (None: none) to both, run `frames` frames, compare. -> result or None (not applied)."""
    o, b = run.o, run.b
    o.restore(ostate)
    b.restore(bstate)
    w0, r0 = o.watch, o.reading
    o.watch, o.reading = set(), None
    reg = None
    if v is not None and v[1] == 'writer':
        e, t = v[2]
        how = drive(run, ostate, bstate, e, t)
        o.watch, o.reading = w0, r0
        if how is None:
            return None                          # nothing in the call graph changes the writer's target from here
        if how is False:
            return {'frames': 0, 'found': [], 'lost': [(f, 'the writer routine did not return in the build')],
                    'state': collections.Counter()}
        o.watch, o.reading = set(), None
        v = (v[0] + ' via 0x%04X%s' % how, v[1], v[2])
    elif v is not None:
        d, reg = delta_of(run, v)
        if not d and reg is None:
            o.watch, o.reading = w0, r0
            return None
        for x, val in d.items():
            o.poke(x, val)
            b.poke(x, val)
        if reg is not None:
            o.R[reg[0]] = b.R[reg[0]] = reg[1]
    log = []
    run.run_orig(frames, log, keys=False, frame0=f, audit=False)
    o.watch = w0
    o.reading = r0
    out = {'frames': 0, 'found': [], 'not_compared': collections.Counter()}
    info = {}
    run.run_build(log, None, (), frame_check(out, v[0] if v else 'none'), info)
    out['lost'], out['state'] = info['lost'], info['state']
    return out


def verdict(res):
    bad = [x for x in res['found'] + res['variant_faults'] if x.get('major') and x.get('real', True)]
    if res['frames'] == 0:
        return 'NOT RUN'
    if bad or res.get('rom_writes'):
        return 'FAULT'
    # own bytes but none of them ran: nothing was tested (the start keys never reached play), never a pass
    return 'NOT REACHED' if res.get('own') and not res['sites'] else 'PASS'


def summary(res, limit=12):
    """Text lines: verdict, counts, faults grouped (kind, hook, input)."""
    lines = ['Hook diff : %s - %d frame(s) compared, %d site(s), %d variation(s), %.0f s' % (
        res['verdict'], res['frames'], len(res['sites']), res['variants'], res.get('seconds', 0))]
    if res.get('start_note'):
        lines.append('Start     : ' + res['start_note'])
    if res.get('rom_writes'):
        from .pacerun import rom_writes_text
        lines.append('ROM write : ' + rom_writes_text(res['rom_writes']))
    if res['not_compared']:
        lines.append('Not compared: ' + ', '.join('%s %d' % kv for kv in res['not_compared'].items()))
    if res['lost']:
        lines.append('Re-synced : %d frame(s) the build could not follow (not compared), first frame %d: %s' % (
            len(res['lost']), res['lost'][0][0], res['lost'][0][1]))
    if res.get('cut'):
        lines.append('Cut spans : %d frame point(s) after a hooked routine ran past SPAN_LIMIT (found by all arrivals)'
                     % res['cut'])
    if res['state']:
        top = res['state'].most_common(6)
        lines.append('Game RAM  : %d address(es) the build left unlike the original at frame points (re-synced where the original writes): %s' % (
            len(res['state']), ', '.join('%s x%d' % (('0x%04X' % a) if isinstance(a, int) else '0x%04X(bank %d)' % (a[1], a[0]), c)
                                         for a, c in top)))
    for d in res['diverged'][:4]:
        lines.append('Diverged  : hook %s, input %s: the build ran the game differently (frame %s: %s)' % (
            d['site'], d['input'], d['frame'], d['why']))
    minor = [x for x in res['found'] if not x.get('major')]
    if minor:
        lines.append('Minor     : %d small difference(s) (lines, dots: under 4 x 4 or %d px) in %d frame(s), not faults' % (
            len(minor), MIN_MAJOR, len({x['frame'] for x in minor})))
    g = collections.OrderedDict()
    for x in [x for x in res['found'] if x.get('major')]:
        k = ('none', x['kind'], ','.join(site_name(tuple(s)) for s in x.get('sites', ())[:3]) or 'any', True)
        g.setdefault(k, []).append(x)
    for x in sorted(res['variant_faults'], key=lambda x: not x.get('real')):
        g.setdefault((x['input'], x['kind'], x['site'], x.get('real')), []).append(x)
    for (inp, kind, site, real), xs in list(g.items())[:limit]:
        e = xs[0]
        lines.append('%s: %s at hook %s, input %s: %d frame(s), first frame %s, %s px at %s' % (
            'Fault     ' if real else 'Lead      ', kind, site, inp, len(xs), e.get('frame'), e.get('px'), e.get('box')))
    if len(g) > limit:
        lines.append('More      : %d more group(s)' % (len(g) - limit))
    for s, d in list(res['sites'].items())[:12]:
        lines.append('Site      : %s arrivals %d, tables %s, scalars %d, writers run %d, static %d, UNPROVEN %d, variations %d, faults %d' % (
            s, d['arrivals'], ' '.join(d['tables']) or '-', d['scalars'], len(d['writers_run']), len(d['writers_static']),
            len(d['unproven']), d['variants'], d['faults']))
    return lines


# `--start auto`: start keys tried in turn on the original alone; the one whose run executes the most hooked addresses wins
START_LADDER = ('', 'SPACE', 'ENTER', '1', '0', 'SPACE then 1', 'ENTER then 1', '1 then SPACE', '0 then 1',
                'SPACE then ENTER then 1 then 0', '1 then 2 then 3 then 4 then 5 then 0 then SPACE then ENTER',
                'ENTER then SPACE then 5 then 1 then 0')


PLAY_TURN = 150                          # default play: frames before the held direction turns
PLAY_TAP = (90, 120)                     # default play: ENTER tapped 4 frames at 90 after the start, then every 120


def _schedule(start, keys, frames=6000):
    """The start keys, then `keys` held; no keys given: fire held with LEFT and RIGHT in turn (room changes both ways) and
    ENTER tapped now and then (menus, boxes, inventories open and close), the same input on both sides."""
    from . import pacerun
    from .simrun import parse_keys
    st = pacerun.start_keys(start)
    after = max([(c if c is not None else a) + 1 for a, c, _ in parse_keys(st)] or [0])
    if keys is not None:
        return pacerun.schedule(st, list(keys), after)
    out = pacerun.schedule(st, [], after)
    for i, f in enumerate(range(after, frames, PLAY_TURN)):
        out.append((f, f + PLAY_TURN - 1, ['K:FIRE', 'K:LEFT' if i % 2 == 0 else 'K:RIGHT']))
    for f in range(after + PLAY_TAP[0], frames, PLAY_TAP[1]):
        out.append((f, f + 3, ['ENTER']))
    return out


# when no ladder start runs a hooked address: every single key in turn (MASH_GAP frames apart), common start keys first
MASH_KEYS = ('K:FIRE', 'S', 'P', '5', '2', '3', '4', '6', '7', '8', '9', 'Y', 'N', 'K', 'J', 'G', 'C', 'M', 'L', 'Z', 'X', 'Q',
             'A', 'O', 'I', 'U', 'T', 'E', 'W', 'R', 'D', 'F', 'H', 'V', 'B', 'SPACE', 'ENTER', '1', '0')
MASH_GAP = 25


def mash(order):
    return '; '.join('%d-%d:%s' % (10 + i * MASH_GAP, 13 + i * MASH_GAP, k) for i, k in enumerate(order))


def start_end(start):
    """The frame after a start schedule's last press."""
    from . import pacerun
    from .simrun import parse_keys
    return max([(c if c is not None else a) + 1 for a, c, _ in parse_keys(pacerun.start_keys(start))] or [0])


def pick_start(z80, nex, frames, keys=None, ladder=START_LADDER):
    """The ladder's start keys, each run on the original for `frames`; none runs a hooked address: the key mash, forwards
    and backwards, each run 300 frames past its last key. -> (best start, [(start, sites reached)]). Ties keep the earlier
    (shorter) start."""
    rows, best, cache = [], [0, ''], {}

    def trial(st, n):
        o, b, _ = start_sides(z80, nex, cache)
        run = Run(o, b, _schedule(st, keys, n))
        try:
            run.run_orig(n, [], audit=False)
        except Exception:               # noqa: BLE001 - a start that crashes the original simply loses
            pass
        rows.append((st if len(st) < 60 else 'key mash (%d keys)' % (st.count(';') + 1), len(run.sites)))
        if len(run.sites) > best[0]:
            best[:] = [len(run.sites), st]
    for st in ladder:
        trial(st, frames)
    if not best[0]:
        for order in (MASH_KEYS, MASH_KEYS[::-1]):
            st = mash(order)
            trial(st, max(frames, start_end(st) + 300))
    return best[1], rows


def run_files(z80, nex, frames=300, start='', keys=None, samples=3, budget=None, progress=None):
    tried = None
    if start == 'auto':
        start, tried = pick_start(z80, nex, frames, keys)
        frames = max(frames, start_end(start) + 300)     # a long start (the key mash) still gets play after it
        if progress:
            progress('start keys: %r (sites reached per start: %s)' % (start if len(start) < 60 else 'key mash',
                                                                         ', '.join('%r %d' % r for r in tried)))
    o, b, note = start_sides(z80, nex)
    if progress and note:
        progress('start: ' + note)
    res = check(o, b, frames, _schedule(start, keys, frames), samples, budget=budget, progress=progress)
    res['start'], res['start_tried'], res['start_note'] = start, tried, note
    return res


# ------------------------------------------------------------------ the selfcheck: a made-up game, no game data

class _Asm:
    """A few bytes of Z80 at a time with labels: emit(bytes or label names; ('rel', name) is a JR/DJNZ offset)."""

    def __init__(self, mem):
        self.mem, self.at, self.labels, self.fix = mem, 0, {}, []

    def org(self, a):
        self.at = a
        return self

    def label(self, name):
        self.labels[name] = self.at
        return self

    def emit(self, *items):
        for x in items:
            if isinstance(x, int):
                self.mem[self.at] = x
                self.at += 1
            elif isinstance(x, tuple):
                self.fix.append((self.at, 'rel', x[1]))
                self.at += 1
            else:
                self.fix.append((self.at, 'abs', x))
                self.at += 2
        return self

    def done(self):
        for a, how, name in self.fix:
            t = self.labels[name]
            if how == 'rel':
                self.mem[a] = (t - a - 1) & 255
            else:
                self.mem[a], self.mem[a + 1] = t & 255, t >> 8
        return self.mem


POSX, POSY, ASK, DONE, MSG, ROOMCHG, CNT, OLDX, OLDY, TAB = 0x7000, 0x7001, 0x7002, 0x7003, 0x7004, 0x7005, 0x7006, 0x7007, 0x7008, 0x7100


def made_up_game():
    """A 48K game in the shape of the faults this tester exists for: a plotter draws an 8 x 8 figure through a row table
    (0x7100); a room routine, never run in play, clears the screen and, when a flag asks, turns the table round (the
    world drawn upside down); at frame 120 a message box is drawn clear of the figure. -> 64K memory."""
    mem = [0] * 0x10000
    mem[0x38], mem[0x39] = 0xFB, 0xC9                                   # IM 1: EI / RET
    mem[ATTR:SCREEN_END] = [0x38] * 768                                 # black ink on white paper
    for y in range(192):
        a = 0x4000 | (y & 7) << 8 | (y & 0x38) << 2 | (y & 0xC0) << 5
        mem[TAB + 2 * y], mem[TAB + 2 * y + 1] = a & 255, a >> 8
    mem[POSX], mem[POSY], mem[OLDX], mem[OLDY] = 4, 100, 4, 100
    w = lambda a: (a & 255, a >> 8)                                     # noqa: E731
    m = _Asm(mem)
    m.org(0x8000).emit(0xF3, 0x31, 0x00, 0xFF, 0xED, 0x56, 0xFB).label('loop').emit(
        0x76, 0x3A, *w(ROOMCHG), 0xA7, 0xC4, 'room', 0xCD, 'plot', 0xCD, 'move', 0xCD, 'msg', 0x18, ('rel', 'loop'))
    m.org(0x8800).label('plot').emit(                                   # erase at the old place, draw at the new
        0x3A, *w(OLDY), 0x4F, 0x3A, *w(OLDX), 0x47, 0xAF, 0xCD, 'rows',
        0x3A, *w(POSY), 0x32, *w(OLDY), 0x4F, 0x3A, *w(POSX), 0x32, *w(OLDX), 0x47, 0x3E, 0xFF, 0xCD, 'rows', 0xC9)
    m.org(0x8840).label('rows').emit(                                   # A to 8 rows from row C at byte column B
        0x5F, 0x16, 0x08).label('r').emit(
        0x69, 0x26, 0x00, 0x29, 0x7C, 0xC6, TAB >> 8, 0x67, 0x7E, 0x23, 0x66, 0x6F, 0x7D, 0x80, 0x6F, 0x73,
        0x0C, 0x15, 0x20, ('rel', 'r'), 0xC9)
    m.org(0x8900).label('move').emit(                                   # a byte column right every 8 frames
        0x21, *w(CNT), 0x34, 0x7E, 0xE6, 0x07, 0xC0, 0x21, *w(POSX), 0x34, 0x7E, 0xFE, 26, 0xD8, 0x36, 0x02, 0xC9)
    m.org(0x8A00).label('msg').emit(                                    # frame 120: the box, top left
        0x3A, *w(CNT), 0xFE, 120, 0xC0, 0x3E, 0x01, 0x32, *w(MSG),
        0x06, 0x02, 0x0E, 0x08, 0x3E, 0xFF, 0xCD, 'rows', 0x06, 0x03, 0x0E, 0x08, 0x3E, 0xFF, 0xCD, 'rows',
        0x06, 0x04, 0x0E, 0x08, 0x3E, 0xFF, 0xCD, 'rows', 0xC9)
    m.org(0x9000).label('flip').emit(                                   # the guard, then the table turned round
        0x3A, *w(ASK), 0x47, 0x3A, *w(DONE), 0xA8, 0xC8,
        0x21, *w(TAB), 0x11, *w(TAB + 382), 0x06, 96).label('f').emit(
        0x4E, 0x1A, 0x77, 0x79, 0x12, 0x23, 0x13, 0x4E, 0x1A, 0x77, 0x79, 0x12, 0x23, 0x1B, 0x1B, 0x1B, 0x10, ('rel', 'f'),
        0x3A, *w(DONE), 0xEE, 0x01, 0x32, *w(DONE), 0xC9)
    m.org(0x9100).label('room').emit(                                   # a new room: screen cleared, the flip
        0x21, 0x00, 0x40, 0x11, 0x01, 0x40, 0x01, 0xFF, 0x17, 0x36, 0x00, 0xED, 0xB0, 0xCD, 'flip',
        0xAF, 0x32, *w(ROOMCHG), 0xC9)
    return m.done()


def made_up_build(mem, flip=True, box=True):
    """The game with its plotter hooked to sprite 0 (an 8 x 8 pattern). flip: the hook follows the turned table
    (top row 184 - Y); box: the hook keeps the figure shown while the message is up. Both False: the v1.4 faults."""
    b = list(mem)
    w = lambda a: (a & 255, a >> 8)                                     # noqa: E731
    b[0x8800:0x8803] = [0xC3, 0x00, 0xA0]                               # JP hook
    b[0xA0F0] = 1                                                       # patterns not yet sent
    for r in range(16):
        for c in range(16):
            b[0xA100 + 16 * r + c] = 0xFF if r < 8 and c < 8 else 0xE3
    m = _Asm(b)
    m.org(0xA000).emit(0x3A, 0xF0, 0xA0, 0xFE, 0x01, 0x20, ('rel', 'go'),
                       0x3E, 0x02, 0x32, 0xF0, 0xA0, 0x01, 0x3B, 0x30, 0xAF, 0xED, 0x79,
                       0x21, 0x00, 0xA1, 0x01, 0x5B, 0x00, 0xED, 0xB3, 0xED, 0x91, 0x15, 0x01).label('go').emit(
        0xED, 0x91, 0x34, 0x00, 0x3A, *w(POSX), 0x87, 0x87, 0x87, 0xC6, 32, 0xED, 0x92, 0x35, 0x3A, *w(POSY))
    if flip:
        m.emit(0x47, 0x3A, *w(DONE), 0xA7, 0x78, 0x28, ('rel', 'up'), 0x3E, 184, 0x90).label('up')
    m.emit(0xC6, 32, 0xED, 0x92, 0x36, 0xED, 0x91, 0x37, 0x00)
    if box:
        m.emit(0xED, 0x91, 0x38, 0x80, 0xC9)
    else:
        m.emit(0x3A, *w(MSG), 0xA7, 0x3E, 0x80, 0x28, ('rel', 'v'), 0xAF).label('v').emit(0xED, 0x92, 0x38, 0xC9)
    return m.done()


LCNT, LPOS = 0x7300, 0x7302


def made_up_long_game():
    """A 48K game whose room routine (frame 20 on) runs a draw loop for some 100,000 instructions over several frames,
    calling a one-byte plotter each pass: the span of a hooked routine cut at SPAN_LIMIT. -> 64K memory."""
    mem = [0] * 0x10000
    mem[0x38], mem[0x39] = 0xFB, 0xC9
    mem[ATTR:SCREEN_END] = [0x38] * 768
    w = lambda a: (a & 255, a >> 8)                                     # noqa: E731
    m = _Asm(mem)
    m.org(0x8000).emit(0xF3, 0x31, 0x00, 0xFF, 0xED, 0x56, 0xFB).label('loop').emit(
        0x76, 0x3A, *w(LCNT), 0x3C, 0x32, *w(LCNT), 0xFE, 20, 0xCC, 'room', 0x18, ('rel', 'loop'))
    m.org(0x8800).label('plot').emit(0x77, 0xC9)                        # LD (HL),A
    m.org(0x9100).label('room').emit(0x21, 0x00, 0x00, 0x22, *w(LPOS)).label('rl').emit(
        0x2A, *w(LPOS), 0x7D, 0xE6, 0x07, 0xC6, 0x40, 0x67, 0x2E, 12, 0x3A, *w(LPOS), 0xCD, 'plot',
        0x2A, *w(LPOS), 0x23, 0x22, *w(LPOS), 0x7C, 0xFE, 0x18, 0x38, ('rel', 'rl'), 0xC9)
    return m.done()


def made_up_long_build(mem):
    """Its plotter and the room's first bytes hooked; each hook runs extra instructions before the game's work."""
    b = list(mem)
    b[0x8800:0x8803] = [0xC3, 0x00, 0xA0]
    b[0xA000:0xA016] = [0] * 20 + [0x77, 0xC9]
    b[0x9100:0x9103] = [0xC3, 0x00, 0xA1]
    b[0xA100:0xA10B] = [0] * 5 + [0x21, 0x00, 0x00, 0xC3, 0x03, 0x91]
    return b


def flat_original(mem, pc=0x8000):
    from skoolkit.simulator import Simulator
    sim = Simulator(tap_class(list)(mem), {})
    sim.registers[24] = pc
    side = Side(sim)
    side.inner = None
    return side


def selfcheck(frames=240):
    """The tester tested on the made-up game: a do-nothing build and the fixed hook PASS; the hook that hides the
    figure under the box and the one that draws it upright in the turned world FAIL, each on its own fault, with
    the room routine (never run in play) found as the writer's driver and its table writer reported UNPROVEN.
    -> [problem]"""
    game = made_up_game()
    bad = ghost_check() + kept_check()
    runs = {}
    b = flat_build(list(game))                                # agrees with the original in everything, but a ROM swallowed a hook's write
    b.R[24], b.rom_writes = 0x8000, {(0x2802, 0x2810): (0x5A, 0)}
    res = check(flat_original(game), b, 60, samples=1, warm=20)
    if res['verdict'] != 'FAULT' or 'writes into ROM' not in '\n'.join(summary(res)):
        bad.append('a hook\'s write into ROM: %s, wanted FAULT' % res['verdict'])
    for name, mem in (('do-nothing', list(game)), ('fixed', made_up_build(game)),
                      ('box fault', made_up_build(game, box=False)), ('flip fault', made_up_build(game, flip=False))):
        b = flat_build(mem)
        b.R[24] = 0x8000
        runs[name] = res = check(flat_original(game), b, frames, samples=2, warm=40)
        faults = [x for x in res['found'] + res['variant_faults'] if x.get('major') and x.get('real', True)]
        base = [x for x in res['found'] if x.get('major')]
        drive = [x for x in res['variant_faults'] if x.get('real')]          # (the box build fails driven too: hidden there as well)
        want = {'do-nothing': 'PASS', 'fixed': 'PASS', 'box fault': 'FAULT', 'flip fault': 'FAULT'}[name]
        if res['verdict'] != want:
            bad.append('%s build: %s, wanted %s (%s)' % (name, res['verdict'], want,
                                                         '; '.join('%s %s %s' % (x['kind'], x.get('input', 'none'), x['box'])
                                                                   for x in faults[:3])))
        if name == 'box fault' and not any(x['kind'] == 'missing' and x['frame'] >= 120 for x in base):
            bad.append('box fault build: the hidden figure was not found missing in the normal frames')
        if name == 'flip fault':
            if base:
                bad.append('flip fault build: a fault in the normal frames (%s)' % base[0]['kind'])
            if not any('via 0x9100' in x.get('input', '') for x in drive):
                bad.append('flip fault build: the turned table was not driven through the room routine (%s)' % (
                    [x.get('input') for x in res['variant_faults']][:3]))
        if name == 'fixed' and not any(u.endswith('0x9009') for u in res['unproven']):
            bad.append('fixed build: the table writer no run executed is not listed UNPROVEN (%s)' % res['unproven'][:4])
    # a hooked routine longer than SPAN_LIMIT across frame ends: the point after the cut is found by all arrivals, no slip
    long = made_up_long_game()
    b = flat_build(made_up_long_build(long))
    b.R[24] = 0x8000
    res = check(flat_original(long), b, 60, samples=1, warm=10)
    if res['verdict'] != 'PASS' or not res.get('cut') or res['lost'] or res['frames'] < 50:
        bad.append('long draw loop build: %s, %d cut point(s), %d lost, %d frame(s) compared, wanted PASS with cut points '
                   'matched (%s)' % (res['verdict'], res.get('cut', 0), len(res['lost']), res['frames'],
                                     '; '.join('%s %s' % (x['kind'], x['box']) for x in res['found'][:3])))
    # a build whose resume code enters the game at its entry while the snapshot waits for a key (the ROM's PAUSE 0):
    # meet() finds the entry and taps the key; the fixed hook then PASSes from there
    wait = _Asm(list(made_up_game())).org(0x6000).label('w').emit(
        0x76, 0x3E, 0x7F, 0xDB, 0xFE, 0xE6, 0x01, 0x20, ('rel', 'w'), 0xC3, 0x00, 0x80).done()
    o = flat_original(wait, 0x6000)
    o.R[12], o.R[26], o.R[27] = 0xFF00, 1, 1
    bm = made_up_build(wait)
    bm[0xA800:0xA803] = [0xC3, 0x00, 0x80]                              # the hand-off: JP the game's entry
    b = flat_build(bm)
    b.R[24] = 0xA800
    try:
        b, at, fr = meet(o, b)
        res = check(o, b, 160, samples=1, warm=20)
        if at != 0x8000 or fr < MEET_TAP[0] or res['verdict'] != 'PASS' or res['lost']:
            bad.append('start met at 0x%04X after %d frame(s), %s, %d lost: wanted 0x8000 after the key tap, PASS'
                       % (at, fr, res['verdict'], len(res['lost'])))
    except RuntimeError as e:
        bad.append(str(e))
    return bad


def jsonable(res):
    def conv(x):
        if isinstance(x, dict):
            return {str(k): conv(v) for k, v in x.items()}
        if isinstance(x, (list, tuple, set)):
            return [conv(v) for v in x]
        return x
    return conv(res)


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m nexclash.hookdiff', description=__doc__.split('\n')[0])
    ap.add_argument('z80', nargs='?')
    ap.add_argument('nex', nargs='?')
    ap.add_argument('--selfcheck', action='store_true', help='the made-up game: fixed and do-nothing builds pass, faults fail')
    ap.add_argument('--frames', type=int, default=300)
    ap.add_argument('--start', default='', help='start keys (pacerun form); "auto": the ladder, most hooked addresses run wins')
    ap.add_argument('--keys', default=None, help='held keys after the start (default: fire with LEFT / RIGHT in turn, ENTER tapped); "" for none')
    ap.add_argument('--samples', type=int, default=3)
    ap.add_argument('--budget', type=float, default=None, help='seconds for the variations')
    ap.add_argument('--json')
    ap.add_argument('--pictures', help='folder: a PNG of the first frame of each fault (original | build | difference)')
    a = ap.parse_args(argv)
    if a.selfcheck:
        bad = selfcheck()
        print('hookdiff selfcheck: %s' % ('OK' if not bad else 'FAIL\n  ' + '\n  '.join(bad)))
        return 1 if bad else 0
    if not (a.z80 and a.nex):
        ap.error('z80 and nex are needed')
    keys = None if a.keys is None else [k for k in a.keys.split(',') if k]
    res = run_files(a.z80, a.nex, a.frames, a.start, keys, a.samples, a.budget,
                    progress=lambda s: print('progress  : ' + s, file=sys.stderr, flush=True))
    print('\n'.join(summary(res)))
    if a.pictures:
        for name, label, kind, f in write_pictures(res, a.pictures):
            print('Picture   : %s (%s, input %s, frame %s)' % (name, kind, label, f))
    if a.json:
        json.dump(jsonable({k: v for k, v in res.items() if k != 'pics'}), open(a.json, 'w'), indent=1, default=str)
    return {'PASS': 0, 'FAULT': 1}.get(res['verdict'], 2)


if __name__ == '__main__':
    sys.exit(main())
