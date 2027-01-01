"""Rod-Land, "Painted scenery": the check of the finished build over the whole recording (games/rod_land.md).

    python -m nexclash.rod_land_painted_check record RZX EVENTS            the original's states at every place the build hooks, once
    python -m nexclash.rod_land_painted_check run BUILD.nex PACK.nxb EVENTS GAME.z80 [FIRST LAST]       scenes FIRST to LAST as they come in the recording
    python -m nexclash.rod_land_painted_check faults BUILD.nex PACK.nxb EVENTS GAME.z80                 broken builds: each must be found

The build is the file, started by its own set-up with the pack on a model card; one Next lasts from the first scene of a run to its last. At
every place the original and the build run from the original's state: memory, registers, flags, slots, speed and interrupts must be the same
afterwards. At every change of screens and every step of a dissolve the picture of the Next (screen, Layer 2, sprites, palettes, clip windows)
is compared with a second painter, Painter: it knows the paintings and the original's memory, and nothing of the build's tables. Where the
original draws its figures is looked at in the original's own screen: every dot its figures change must lie under a painted one.
"""
import collections
import hashlib
import json
import os
import pickle
import sys
import zlib

import numpy as np

from . import esxsim, hooklib, hwaddr, nxb, rod_land as rl, rod_land_art as art, rod_land_painted as rp

S, PAGE = art.S, 8192                                           # not-address: a page
AT = {S('local.figures.start'): 'l', S('local.pass.flipped'): 'c', S('local.boss.call'): 'b', S('local.crocs.start'): 'k', S('local.scene.end'): 'n',
      S('local.scene.load'): 'o', S('local.dissolve.call'): 'f'}
OUT = {'l': rl.EXITS['l'], 'c': rl.EXITS['c'], 'b': rl.EXITS['b'], 'k': rl.EXITS['k'], 'n': rl.EXITS['n'], 'o': (S('local.scene.load') + 6,), 'f': (rl.FADE_END,)}
DEAD = dict(rl.DEAD, o=(), f=(15,))                               # R after a dissolve's HALTs is a matter of time, not of the code
LINES, T_LINE, FRAME = 176, 228, 70908                          # not-address: lines of the play area; the 128K's T
KEY = 0xE3                                                      # not-address: Layer 2's see-through colour
CARD_PATH = '/AA test/rl.nxb'


# ---- the recording, once -----------------------------------------------------------------------------------------------------------------
def record(rzx, to):
    from . import rzx as RZ
    idx, fr, last = [], [0], [None]
    with open(to + '.bin', 'wb') as f:
        def on(pc, sim):
            M = sim.memory
            a = np.frombuffer(b''.join(bytes(M.banks[b]) for b in range(8)), np.uint8)
            whole = last[0] is None or AT[pc] == 'o'
            d = zlib.compress((a if whole else a ^ last[0]).tobytes(), 1)
            last[0] = a
            idx.append((AT[pc], fr[0], tuple(sim.registers), M.o7ffd, whole, f.tell(), len(d)))
            f.write(d)

        def end(sim):
            fr[0] += 1
        got = RZ.trace(rzx, set(AT), on, on_frame_end=end)
    with open(to + '.idx', 'wb') as f:
        pickle.dump((AT, idx), f)
    return got, len(idx)


def has_music(n):
    """Is it a build with "Atari ST music"? Its player has a jump where the game's writes the chip's registers"""
    if not hasattr(n, 'musical'):                               # asked first when the build's file has just been taken in
        n.musical = n.pages[13][S('local.music.at.write') & PAGE - 1] == 0xC3                 # not-address: bank 6; JP
    return n.musical


def under(n):
    """Bytes under the game's stack that a hook may use: the music's calls come on top of a hook's own"""
    return 80 if has_music(n) else 64                           # not-address: bytes


def by_music(n, p, i, a, b):
    """Two words of bank 2 are others with the music: the interrupt in play, and the stack pointer the cells' drawing keeps, which is called from one call further down"""
    if p != 4 or not has_music(n):
        return False
    at = S('local.data.page.isr') & PAGE - 1
    if i in (at, at + 1):
        return n.pages[4][at] | n.pages[4][at + 1] << 8 == int(rl.load_profile()['music_hooks']['syms']['mu_isr'], 16)
    return i in (0xDAF, 0xDB0) and int(a) - int(b) in (0, 2, -254, 1, -255)                  # not-address: 0x8DAF, a page's bytes

class Events:
    def __init__(self, at):
        with open(at + '.idx', 'rb') as f:
            _, idx = pickle.load(f)
        self.idx = idx
        self.f = open(at + '.bin', 'rb')
        self.loads = [i for i, e in enumerate(idx) if e[0] == 'o']

    def __call__(self, first, last):
        """The events from scene load number first to before load number last + 1: (kind, frame, registers, 7FFD, sixteen pages)"""
        a = self.loads[first]
        b = self.loads[last + 1] if last + 1 < len(self.loads) else len(self.idx)
        now = None
        for kind, frame, R, o7, whole, at, n in self.idx[a:b]:
            self.f.seek(at)
            d = np.frombuffer(zlib.decompress(self.f.read(n)), np.uint8)
            now = d if whole else now ^ d
            if kind in OUT:
                m = now.tobytes()
                yield kind, frame, list(R), o7, [m[k * PAGE:(k + 1) * PAGE] for k in range(16)]


# ---- a Next --------------------------------------------------------------------------------------------------------------------------------
class Machine(hooklib.NextModel):
    """A Next: eight slots of 8K pages, NextRegs, palettes, clip windows, Layer 2, sprites, the card. next: False = the original's 128K"""

    def __init__(self, rom, card=None):
        from .sk import rw_simulator
        sim = rw_simulator()(bytearray(65536), {})
        hooklib.NextModel.__init__(self, sim, t_line=T_LINE, lines=311)
        self.pages = {(0xFF, 0): bytearray(rom[:PAGE]), (0xFF, 1): bytearray(rom[PAGE:])}
        self.slots, self.m, self.card = [None] * 8, sim.memory, card
        self.pal = np.full((8, 256), 0x155, np.int32)           # not-address: a colour nobody asked for
        self.palx, self.half = 0, None
        self.clips = {0x18: [0, 255, 0, 191], 0x19: [0, 255, 0, 191], 0x1A: [0, 255, 0, 191]}
        self.clipn = dict.fromkeys(self.clips, 0)
        self.l2on, self.o7, self.bad, self.touched, self.halted = 0, 0, [], set(), None
        self.nr.update({0x12: 8, 0x14: KEY, 0x15: 0, 0x43: 0, 0x4A: KEY, 0x4B: KEY, 0x8C: 0, 0x0A: 1, 0x1C: 0, 0x16: 0, 0x17: 0, 0x70: 0, 0x71: 0})     # not-address: NextRegs
        self.under = 65536                                      # not-address: the lowest stack
        self.copper, self.copat = bytearray(2048), 0            # not-address: the copper's memory

    def key(self, s, p):
        return (p, s) if p == 0xFF else p

    def put(self, s, p):
        self.keep(s)                                            # what the slot holds now, also for the page's other slots
        if self.slots[s] == p:
            for j in range(8):
                if j != s and self.slots[j] == p and p != 0xFF:
                    self.keep(j)
            return
        k = self.key(s, p)
        if k not in self.pages:
            if p == 0xFF or p >= 94 or 44 <= p < 48:            # not-address: pages of the G+H menu and beyond a 1MB Next, the loader's
                self.bad.append('page %s is not this build\'s' % (k,))
            self.pages[k] = bytearray(b'\xA5' * PAGE)
        for j in range(8):                                      # the same page in another slot: what was written there
            if j != s and self.slots[j] == p and p != 0xFF:
                self.keep(j)
        self.m[s * PAGE:(s + 1) * PAGE] = self.pages[k]
        self.slots[s] = p

    def keep(self, s):
        """The page in slot s as it was changed there; a page in two slots is one memory: the other slot gets it too"""
        p = self.slots[s]
        if p is None:
            return
        now = self.m[s * PAGE:(s + 1) * PAGE]
        k = self.key(s, p)
        if now == self.pages[k]:
            return
        if p == 0xFF:
            self.bad.append('a write into the ROM')
            return
        self.touched.add(p)
        self.pages[k][:] = now
        for j in range(8):
            if j != s and self.slots[j] == p:
                self.m[j * PAGE:(j + 1) * PAGE] = now

    def flush(self):
        for s in range(8):
            self.keep(s)

    def home(self, o7):
        self.o7 = o7
        n = 2 * (o7 & 7)
        return [0xFF, 0xFF, 10, 11, 4, 5, n, n + 1]

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if 0x50 <= reg <= 0x57:                                 # not-address: NextRegs
            self.put(reg - 0x50, v)                             # not-address: NextReg numbers and bits
        elif reg == 0x40:                                       # not-address: NextReg numbers and bits
            self.palx, self.half = v, None
        elif reg == 0x43:                                       # not-address: NextReg numbers and bits
            self.half = None
        elif reg == 0x41:                                       # not-address: NextReg numbers and bits
            self.colour(v << 1 | (v & 3 != 0))
        elif reg == 0x44:                                       # not-address: NextReg numbers and bits
            if self.half is None:
                self.half = v
            else:
                self.colour(self.half << 1 | v & 1)
                self.half = None
        elif reg == 0x1C:                                       # not-address: NextReg numbers and bits
            for bit, r in ((1, 0x18), (2, 0x19), (4, 0x1A)):    # not-address: NextReg numbers and bits
                if v & bit:
                    self.clipn[r] = 0
        elif reg == 0x61:                                       # not-address: NextReg numbers and bits
            self.copat = self.copat & 0x700 | v
        elif reg == 0x62:                                       # not-address: NextReg numbers and bits
            self.copat = self.copat & 0xFF | (v & 7) << 8
        elif reg == 0x60:                                       # not-address: NextReg numbers and bits
            self.copper[self.copat] = v
            self.copat = self.copat + 1 & 2047                  # not-address: the copper's memory
        elif reg in self.clips:
            self.clips[reg][self.clipn[reg] & 3] = v
            self.clipn[reg] += 1

    def colour(self, c):
        self.pal[self.nr[0x43] >> 4 & 7, self.palx] = c         # not-address: NextReg numbers and bits
        if not self.nr[0x43] & 0x80:                            # not-address: NextReg numbers and bits
            self.palx = self.palx + 1 & 255

    def read_port(self, regs, port):
        if port == 0x253B and 0x50 <= self.sel <= 0x57:         # not-address: NextReg numbers and bits
            return self.slots[self.sel - 0x50]                  # not-address: NextReg numbers and bits
        return hooklib.NextModel.read_port(self, regs, port)

    def write_port(self, regs, port, value, *x):
        hooklib.NextModel.write_port(self, regs, port, value, *x)
        if port == 0x123B:                                      # not-address: Layer 2's port
            self.l2on = value & 2
            if value & 5:
                self.bad.append('Layer 2 over the memory')
        elif port & 0x8002 == 0:                                # not-address: port 0x7FFD
            for s, p in enumerate(self.home(value)):
                self.put(s, p)

    def run(self, R, slots, exits, limit=60000000):
        """From R to one of exits at the same stack level -> its lowest SP, None when it does not come back. halted(): at every HALT"""
        sim = self.sim
        r = sim.registers
        self.real, self.t_last = self.now(), R[25]
        r[:] = R
        for s, p in enumerate(slots):
            self.put(s, p)
        ops, m, sp, low = sim.opcodes, sim.memory, R[12], R[12]
        for _ in range(limit):
            pc = r[24]
            if pc in exits and r[12] == sp:
                return low
            op = m[pc]
            if op == 0x76:                                      # not-address: HALT: to the next frame
                if self.halted:
                    self.halted()
                w = self.t_line * self.lines
                self.real += w - self.now() % w
                self.c['halts'] += 1
                r[24] = pc + 1
                continue
            if pc == 8 and self.nr[0x0A] & 0x10 and self.card:  # not-address: RST 8 with the card's ROM
                self.card.rst8(r, m, {**self.nr, 0x50: self.slots[0], 0x51: self.slots[1]})      # not-address: NextReg numbers and bits
                continue
            ops[op]()
            if PAGE * 2 <= r[12] < low:                         # the music's player has a stack of its own, in its page
                low = r[12]
        return None

    def by_line(self):
        """The game's 256 colours at each line on show: as they are, or as the copper changes them on the way"""
        pal = self.pal[4 if self.nr[0x43] & 2 else 0].copy()    # not-address: NextReg numbers and bits
        mode = self.nr.get(0x62, 0) >> 6                        # not-address: NextReg numbers and bits
        if not mode:
            return [pal] * 192
        if mode != 3 or self.nr[0x43] & 0xF2:                   # not-address: from the start at every picture; it writes the colours in use
            self.bad.append('the copper runs in mode %d, colours %02X' % (mode, self.nr[0x43]))      # not-address: NextReg numbers and bits
        code = [(self.copper[i] << 8 | self.copper[i + 1]) for i in range(0, 2048, 2)]
        out, x = [], self.palx
        for _ in range(2):                                      # the second time round it finds what the first left
            out, i, y = [], 0, 0
            while y < 192 and i < 1024:
                c = code[i]
                if c & 0x8000:                              # not-address: the WAIT of the copper
                    line, col = c & 511, c >> 9 & 63
                    if line >= 192:                             # nothing more on show; 0xFFFF ends it
                        break
                    while len(out) <= line - (col < 32):        # the line itself keeps its colours when the place is right of the picture
                        out.append(pal.copy())
                    y = line
                else:
                    reg, v = c >> 8, c & 255
                    if reg == 0x40:                             # not-address: NextReg numbers and bits
                        x = v
                    elif reg == 0x41:                           # not-address: NextReg numbers and bits
                        pal[x] = v << 1 | (v & 3 != 0)
                        x = x + 1 & 255
                    else:
                        self.bad.append('the copper writes NextReg %02X' % reg)
                i += 1
            while len(out) < 192:
                out.append(pal.copy())
        return out[:192]

    # ---- what is on the screen: 192 x 256 numbers RRRGGGBBB ----
    def picture(self, screen=None):
        pal = self.pal
        out = np.full((192, 256), self.nr[0x4A] << 1 | (self.nr[0x4A] & 3 != 0), np.int32)       # not-address: NextReg numbers and bits
        key = self.nr[0x14]                                     # not-address: NextReg numbers and bits
        act = self.nr[0x43]                                     # not-address: NextReg numbers and bits

        def ula():
            p = np.frombuffer(bytes(screen), np.uint8)
            bits = rl.screen_bits(screen)
            at = np.repeat(np.repeat(p[0x1800:0x1B00].reshape(24, 32), 8, 0), 8, 1)     # not-address: the colours
            c = np.where(bits, at & 7 | (at >> 3 & 8), 16 + ((at >> 3 & 7) | (at >> 3 & 8)))
            if act & 1:                                         # ULANext, the ink in the lowest three bits
                if self.nr.get(0x42) != 7:                      # not-address: NextReg numbers and bits
                    self.bad.append('ULANext with another ink')
                c = np.where(bits, at & 7, 128 + (at >> 3))     # not-address: where its papers begin
            v = np.stack([q[l] for q, l in zip(self.by_line(), c)])
            x1, x2, y1, y2 = self.clips[0x1A]                   # not-address: NextReg numbers and bits
            on = np.zeros((192, 256), bool)
            on[y1:y2 + 1, x1:x2 + 1] = True
            return v, on & (v >> 1 != key)

        def layer2():
            on = np.zeros((192, 256), bool)
            if not self.l2on:
                return out, on
            b = 2 * self.nr[0x12]                               # not-address: NextReg numbers and bits
            d = np.frombuffer(b''.join(bytes(self.pages.get(b + i, b'\xA5' * PAGE)) for i in range(6)), np.uint8).reshape(192, 256)
            if self.nr[0x16] or self.nr[0x17] or self.nr[0x70] or self.nr[0x71]:        # not-address: NextReg numbers and bits
                self.bad.append('Layer 2 scrolled or in another size')
            v = pal[5 if act & 4 else 1][d]
            x1, x2, y1, y2 = self.clips[0x18]                   # not-address: NextReg numbers and bits
            on[y1:y2 + 1, x1:x2 + 1] = True
            return v, on & (v >> 1 != key)

        def sprites():
            v, on = np.zeros((224 + 32, 320), np.int32), np.zeros((224 + 32, 320), bool)
            if self.nr[0x15] & 1:                               # not-address: NextReg numbers and bits
                p = pal[6 if act & 8 else 2]
                pat = np.frombuffer(bytes(self.pattern), np.uint8).reshape(128, 16, 8)
                for a in self.attrs:
                    if not a[3] & 0x80:
                        continue
                    x, y = a[0] | (a[2] & 1) << 8, a[1]
                    if x > 304 or y > 224 or not a[3] & 0x40 or a[4] & 0xBF != 0x80:        # not-address: NextReg numbers and bits
                        self.bad.append('a sprite no hook of this build makes: %s' % a)
                        continue
                    q = pat[(a[3] & 63) * 2 + (a[4] >> 6 & 1)]
                    q = np.stack([q >> 4, q & 15], 2).reshape(16, 16)
                    if a[2] & 8:
                        q = q[:, ::-1]
                    if a[2] & 4:
                        q = q[::-1]
                    s = q != self.nr[0x4B] & 15                 # not-address: NextReg numbers and bits
                    v[y:y + 16, x:x + 16][s] = p[(a[2] & 0xF0) + q[s]]
                    on[y:y + 16, x:x + 16] |= s
            v, on = v[32:224, 32:288], on[32:224, 32:288]
            x1, x2, y1, y2 = self.clips[0x19]                   # not-address: NextReg numbers and bits
            c = np.zeros((192, 256), bool)
            c[y1:y2 + 1, x1:x2 + 1] = True
            return v, on & c
        order = {0: 'SLU', 1: 'LSU', 2: 'SUL', 3: 'LUS', 4: 'USL', 5: 'ULS'}.get(self.nr[0x15] >> 2 & 7)       # not-address: NextReg numbers and bits
        f = {'S': sprites, 'L': layer2, 'U': ula}
        self.sprites_on = None
        for k in reversed(order):
            v, on = f[k]()
            if k == 'S':
                self.sprites_on = on
            out = np.where(on, v, out)
        return out

    def line_load(self):
        """The most sprites a line has"""
        n = np.zeros(300, int)
        for a in self.attrs:
            if a[3] & 0x80:
                n[a[1]:a[1] + 16] += 1
        return int(n.max())


# ---- the second painter --------------------------------------------------------------------------------------------------------------------
CELLS = {4: 'platform', 6: 'ladder_top', 8: 'ladder', 12: (0, 0), 14: (16, 0), 16: (0, 16), 18: (16, 16)}       # not-address: a door's quarters: x, y
RED, YELLOW, BOSS = 'platform_red', 'platform_yellow', 'platform_boss'
FRONT = ((0, 80), (16, 80), (224, 80), (240, 80), (0, 128), (16, 128), (224, 128), (240, 128))                  # not-address: scene 30: x, y
MARK_CODES = range(22, 34, 2)                                   # not-address: codes of the score marks


class Painter:
    """What a player should see, from the original's memory and the paintings. Which platforms and flowers a scene has is read from the painter's
    own brief beside the paintings, not from the build."""

    def __init__(self, folder, banks):
        import re
        self.p = p = rp.Paint(folder)
        with open(os.path.join(folder, 'ENGINE_BRIEF.md')) as f:
            text = f.read()
        nums = lambda t: {int(x) - 1 for x in re.findall(r'\d+', t)}
        m = re.search(r'Platform colour by scene: yellow in ([\d, ]+); boss red in ([\d, ]+);', text)
        self.yellow, self.deep = nums(m[1]), nums(m[2])
        t = text[text.index('Flowers by scene'):]
        t = t[t.index(':'):t.index('34 daffodil') + 11]
        self.flower = {int(n) - 1: k for n, k in re.findall(r'(\d+) (poppy|daffodil|violet|sunflower|tulip|carnation)', t)}
        self.names = {a: n for a, n in art.SETS}
        at = S('local.data.scene.sets') - 0xC000                # not-address: bank 6 is paged there
        self.sets = [[self.names.get(int.from_bytes(banks[6][at + 8 * s + 4 * i:at + 8 * s + 4 * i + 2], 'little')) for i in (0, 1)] for s in range(art.SCENES)]
        self.marks = {c: self.mark(banks, c) for c in MARK_CODES}
        self.done = {}
        self.kinds = {}                                         # a figure's kind -> its number in the layer of kinds
        self.panels = {}
        self.ways = collections.Counter()
        self.placed = []                                        # the game's own names and places of what figures() said last
        pics, extra, _, _ = art.pictures(banks)                 # the game's own drawings: what a figure lights and what its mask blackens
        self.own = {q.name: self.stamp(q) for q in pics + extra['blast'] + [extra['half']] if q}

    @staticmethod
    def stamp(q):
        ink, mask = np.zeros((q.h, q.w), bool), np.zeros((q.h, q.w), bool)
        for a, d in ((ink, q.ink), (mask, q.mask)):
            for x, y in d:
                a[y, x] = True
        return ink, mask

    def original(self, before):
        """The game's own screen after its figures, from its screen before them, its drawings and its records"""
        b = before.copy()
        for name, x, y in self.placed:
            ink, mask = self.own[name]
            h, w = ink.shape
            x0, y0, x1, y1 = max(0, x), max(0, y), min(256, x + w), min(LINES, y + h)
            if x0 < x1 and y0 < y1:
                q = b[y0:y1, x0:x1]
                at = slice(y0 - y, y1 - y), slice(x0 - x, x1 - x)
                q[mask[at]] = False
                q[ink[at]] = True
        return b

    def mark(self, banks, code):
        """The game's own little number: its dots (the build may shade them), its edge"""
        m = art.Memory(banks, 0)
        b = rp.Art.cell_dots(m, m.word(S('local.data.cell.routines') + code))
        q = np.pad(b, 1)
        return b, (q[:-2, 1:-1] | q[2:, 1:-1] | q[1:-1, :-2] | q[1:-1, 2:]) & ~b

    def ground(self, scene, cells):
        k = scene, cells
        if k not in self.done:
            if len(self.done) > 60:
                self.done.clear()
            p = self.p
            a = p.places[scene].copy()
            plat = YELLOW if scene in self.yellow else BOSS if scene in self.deep else RED
            for i, c in enumerate(cells):
                n = CELLS.get(c)
                if n is None:
                    continue
                t = p.kit['door'][n[1]:n[1] + 16, n[0]:n[0] + 16] if isinstance(n, tuple) else p.kit[plat if n == 'platform' else n]
                y, x = i // 16 * 16, i % 16 * 16
                a[y:y + 16, x:x + 16] = np.where(t >= 0, t, a[y:y + 16, x:x + 16])
            self.done[k] = a
        return self.done[k]

    def figures(self, m):
        """[(kind, x, y, picture)] in the order the original draws them; m(address) = a byte of the game's fixed memory"""
        out, p = [], self.p
        self.placed = []
        scene = m(S('local.data.scene.number'))
        fig = p.fig
        big = lambda n: 'P%d' % n if n < 84 else '%s%d' % (self.sets[scene][(n - 84) // 20], (n - 84) % 20)

        def add(name, x, y):
            self.ways[name] += 1
            self.placed.append((name, x, y))
            out.append((p.kind[name], x - 1, y - 1, fig[name]))  # a painted figure has a dot of margin
        at = S('local.data.flower')                             # the game's own drawing code of a flower says its phase; the third follows the second
        one, two = S('local.code.flower1'), S('local.code.flower2')
        phase = {one: 'a', two: 'b', 2 * two - one: 'c'}[m(at) | m(at + 1) << 8]
        for i in range(16) if scene in self.flower else ():     # in a scene with a boss the game does not look at its list
            a = S('local.data.items') + 4 * i
            c, y, x = m(a + 2), (m(a) - 0x20) // 16 * 16, m(a) % 16 * 16
            if c == 10:
                out.append(('flower', x, y, p.kit['%s_%s' % (self.flower[scene], phase)]))
            elif c in self.marks:
                out.append(('mark%d' % c, x, y, None))
        if scene == 29:
            out += [('front', x, y, p.kit[BOSS]) for x, y in FRONT]
        for r, k in (('ladder1', 'magic_ladder_pink'), ('ladder2', 'magic_ladder_violet')):
            r = S('local.rec.' + r)
            if m(r + 2):
                for i in range(m(r + 3) or 256):
                    out.append((k, 16 * m(r + 1), 8 * (m(r) + i) - 32, p.kit[k]))
                    self.placed.append(('l', 16 * m(r + 1), 8 * (m(r) + i) - 32))
        rec24 = lambda a: m(a + 3) and m(a) and add(big(m(a + 2)), 2 * m(a + 1), m(a) - 32)
        rec24(S('local.rec.player1'))
        rec24(S('local.rec.player2'))
        for i in range(10):
            a = S('local.rec.small') + 11 * i
            if m(a + 3) and m(a):
                add('S%d' % m(a + 2), 2 * m(a + 1), m(a) - 32)
        for r in ('wand1', 'wand2'):
            a = S('local.rec.' + r)
            if m(a + 3):
                b = m(a + 1) // 4
                b = b - 5 if b < 5 else min(b - 5, 31)
                add('W%d' % m(a + 2), 8 * b, m(a) - 32)
        for i in range(5):
            rec24(S('local.rec.enemies') + 13 * i)
        for r in ('ball1', 'ball2', 'swing1', 'swing2'):
            a = S('local.rec.' + r)
            if m(a + 2) and m(a):
                n = m(a + 4) // 2
                if n >= 2:                                      # the swing's lines: the game changes the table's word
                    n = 2 if m(S('local.data.table.ball') + 4) != S('local.data.art.swing2') & 255 else 3
                add('B%d' % n, m(a + 1) // 4 * 8, m(a) - 32)
        a = S('local.rec.blast')
        if m(a):
            add('X%d' % (m(a + 2) != 0), m(a + 1) // 4 * 8, m(a) - 32)
        return out

    def bosses(self, m):
        """[(x, y, picture)] that stand behind all figures"""
        scene, out = m(S('local.data.scene.number')), []
        fig = self.p.fig
        if scene == 3:
            for i in range(6):
                a = S('local.rec.crocs') + 12 * i
                out.append((m(a + 1) // 4 * 8, m(a) - 32, fig['C%d' % m(a + 2)], 255))
        elif scene in (12, 29, 34):
            a = S('local.rec.boss')
            n, x = m(a + 2), m(a + 1) // 4 * 8
            if 8 < n < 12:                                      # the elephant's other three: the first one 2, 4, 6 dots to the right
                n, x = 8, x + 2 * (n - 8)
            out.append((x, m(a) - 32, fig['C%d' % n], 2 * m(a + 3)))
        return [(x - 1, y - 1, rp.solid(f)[:n + 2], k) for (x, y, f, n), k in zip(out, range(len(out)))]

    def panel(self, m5):
        """Lines 176 to 191 from the original's own panel: its digits and which letters are lit"""
        cells = []
        for r, cs in ((22, (11, 20)), (23, (6, 7, 8, 9, 10, 11, 20, 21, 22, 23, 24, 25, 15, 16))):
            for c in cs:
                cells.append((r, c, bytes(m5[(r & 0x18) << 8 | y << 8 | (r & 7) << 5 | c] for y in range(8))))
        lit = tuple(m5[hwaddr.SCREEN_SIZE + 22 * 32 + c] & 6 != 0 for c in (0, 1, 2, 3, 4, 27, 28, 29, 30, 31))
        k = tuple(cells), lit
        if k not in self.panels:
            p = self.p
            a = p.panel.copy()

            def put(t, x, y):
                q = a[y:y + t.shape[0], x:x + t.shape[1]]
                q[t >= 0] = t[t >= 0]
            put(p.letters[8:16, 0:24], 50, 1)
            put(p.letters[8:16, 24:48], 183, 1)
            put(p.letters[8:16, 48:88], 108, 1)
            for i, on in enumerate(lit):
                y = 16 if on else 32
                if on:
                    put(p.letters[32:48, 8 * (i % 5):8 * (i % 5) + 8], 8 * i if i < 5 else 176 + 8 * i, 0)
                put(p.letters[y:y + 16, 8 * (i % 5):8 * (i % 5) + 8], 8 * i if i < 5 else 176 + 8 * i, 0)
            for r, c, d in cells:
                n = self.digits.index(d)
                put(p.letters[0:8, 8 * n:8 * n + 8], 8 * c, 1 if r == 22 else 8)
            self.panels[k] = a
        return self.panels[k]

    def paint(self, pages, first=False):
        """-> (192 x 256 numbers, what each dot belongs to). first: a scene's first picture, which has no figure and no boss yet"""
        b2 = pages[4] + pages[5]
        m = lambda a: b2[a - 0x8000]                            # not-address: where bank 2 stands
        self.digits = [bytes(m(S('local.data.digits') + 8 * i + y) for y in range(8)) for i in range(10)]
        scene = m(S('local.data.scene.number'))
        cells = b2[S('local.data.cells') - 0x8000:][:176]              # not-address: where bank 2 stands
        out = np.zeros((192, 256), np.int32)
        kind = np.zeros((192, 256), np.uint8)
        out[:LINES] = self.ground(scene, cells)

        def blit(name, x, y, t, on=None):
            h, w = t.shape
            x0, y0, x1, y1 = max(0, x), max(0, y), min(256, x + w), min(LINES, y + h)
            if x0 >= x1 or y0 >= y1:
                return
            t = t[y0 - y:y1 - y, x0 - x:x1 - x]
            s = t >= 0
            out[y0:y1, x0:x1][s] = t[s]
            kind[y0:y1, x0:x1][s] = self.kinds.setdefault(name, len(self.kinds) + 1)
        for x, y, t, _ in () if first else self.bosses(m):
            blit('boss', x, y, t)
        for name, x, y, t in self.figures(m):
            if first and name != 'flower':
                continue
            if t is None:
                b, edge = self.marks[int(name[4:])]
                t = np.where(b, 0x1FF, np.where(edge, 0, -1))
                name = 'mark'
            blit(name, x, y, t)
        out[LINES:] = self.panel(pages[10])
        kind[LINES:] = 255
        return out, kind


# ---- the run -------------------------------------------------------------------------------------------------------------------------------
def rom():
    from skoolkit import ROM128
    with open(ROM128[1], 'rb') as f:
        return f.read()


def dim(v):
    f = lambda c: int(c * 5 / 7 + .5)                           # the ULA's white: 7 bright, 5 not
    return f(v >> 6) << 6 | f(v >> 3 & 7) << 3 | f(v & 7)


class Run:
    def __init__(self, nex, pack, z80, change=None, machine=Machine):
        self.crowded = False                                    # more figures than the recording has: the blast may give way
        from . import nextboot, z80tonex
        banks, _, _ = nextboot.load_nex(nex)
        self.c, self.ex = collections.Counter(), {}
        self.rom = rom()
        self.md5 = {n: hashlib.md5(open(n, 'rb').read()).hexdigest() for n in (nex, pack, z80)}
        with open(pack, 'rb') as f:
            data = f.read()
        self.n = n = machine(self.rom, esxsim.Card({CARD_PATH: data}))
        for b, d in banks.items():
            n.pages[2 * b], n.pages[2 * b + 1] = bytearray(d[:PAGE]), bytearray(d[PAGE:])
        has_music(n)
        n.pages[86][nxb.READER_PATH:nxb.READER_PATH + len(CARD_PATH) + 1] = CARD_PATH.encode() + b'\0'      # not-address: as the loader puts it there
        two = bytes(z80tonex.Z80Snapshot(z80).banks[2])         # the game's own: what differs from it is a hook's
        before = {4: two[:PAGE], 5: two[PAGE:]}
        if change:
            change(n, 'build')
        # the set-up, called as the start-up's code calls it
        n.pages.setdefault(20, bytearray(PAGE))
        R = [0] * 29
        R[12] = 0xDFF0                                          # not-address: the stub's stack
        R[24] = 0xD000                                          # not-address: the set-up
        R[28] = 0
        home = [0xFF, 0xFF, 10, 11, 4, 5, 20, 21]
        n.pages[20][0x1FF0:0x1FF2] = b'\x00\xC0'                # not-address: back to 0xC000
        R[24] = 0xD000                                          # not-address: the set-up
        n.nr[7] = 3                                             # not-address: 28 MHz, as the start-up leaves it
        r = self.call(n, R, home, 0xC000)                       # not-address: where the set-up returns to
        if r is None:
            raise RuntimeError('the set-up did not come back')
        n.flush()
        n.pages[(0xFF, 0)], n.pages[(0xFF, 1)] = bytearray(n.pages[25]), bytearray(n.pages[24])
        n.slots = [None] * 8
        if change:
            change(n, 'started')
        self.sites = {(p, i): n.pages[p][i] for p in (4, 5) for i in range(PAGE) if n.pages[p][i] != before[p][i]}
        self.game = {(p, i) for p in (4, 5) for i in range(PAGE)}
        self.state = bytes(rl.NSTATE)
        self.o = machine(self.rom)
        self.want, self.shade, self.last = None, {}, None
        self.start_time = n.now()
        self.look = None
        self.waits = []
        self.speed = 0

    @staticmethod
    def call(n, R, slots, back, limit=400000000):
        sim, r = n.sim, n.sim.registers
        n.real, n.t_last = n.now(), R[25]
        r[:] = R
        for s, p in enumerate(slots):
            n.put(s, p)
        ops, m = sim.opcodes, sim.memory
        for _ in range(limit):
            pc = r[24]
            if pc == back:
                return True
            if pc == 8 and n.nr[0x0A] & 0x10:                   # not-address: NextReg numbers and bits
                n.card.rst8(r, m, {**n.nr, 0x50: n.slots[0], 0x51: n.slots[1]})         # not-address: NextReg numbers and bits
                continue
            ops[m[pc]]()
        return None

    def fail(self, k, *info):
        self.c[k + '!'] += 1
        self.ex.setdefault(k, [])
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.at,) + info)

    def event(self, kind, frame, R, o7, pages):
        """The original, then the build, from the original's state"""
        n, o = self.n, self.o
        self.at = kind, frame, pages[4][S('local.data.scene.number') - 0x8000]      # not-address: where bank 2 stands
        sp = R[12]
        line = R[25] % FRAME / FRAME * 311                      # not-address: lines
        # the original
        o.slots = [None] * 8
        for p in range(16):
            o.pages[p] = bytearray(pages[p])
        slots = o.home(o7)
        o.nr[7] = 0
        o.real, o.t_last = line * T_LINE, o.R[25]
        masks = []
        if kind == 'f':
            shown = 14 if pages[4][rl.SHOWN & 0x1FFF] & 8 else 10
            full = bytearray(pages[shown])
            full[:0x1800] = b'\xFF' * 0x1800                    # not-address: the pixels
            o.pages[shown] = full

            def halted():
                o.flush()
                masks.append(rl.screen_bits(o.pages[shown]))
            o.halted = halted
            o.run(list(R), slots, OUT[kind])
            o.halted = None
            o.slots = [None] * 8
            for p in range(16):
                o.pages[p] = bytearray(pages[p])
            o.real, o.t_last = line * T_LINE, o.R[25]
        t0 = o.now()
        if o.run(list(R), slots, OUT[kind]) is None:
            raise RuntimeError('the original does not come back from %s' % kind)
        to = o.now() - t0
        o.flush()
        # the build
        n.slots = [None] * 8
        for p in range(16):
            q = bytearray(pages[p])
            for i, v in self.sites_of(p):
                q[i] = v
            n.pages[p] = q
        lo = rl.STV - 0x8000                                    # not-address: where bank 2 stands
        n.pages[4][lo:lo + rl.NSTATE] = self.state
        n.touched, n.bad = set(), []
        n.nr[7] = self.speed                                    # not-address: as the event before left it
        n.real, n.t_last = line * T_LINE, n.R[25]
        n.o7 = o7
        steps = []
        if kind == 'f' and self.want is not None:
            def step():
                n.flush()
                k = len(steps)
                steps.append(1)
                if k < len(masks):
                    self.dissolving(n.picture(n.pages[14 if n.pages[4][rl.SHOWN & 0x1FFF] & 8 else 10]), masks[k], k)       # not-address: the two screens' pages
            n.halted = step
        t0 = n.now()
        try:
            low = n.run(list(R), slots, OUT[kind])
        except Exception as e:
            self.fail('the build stopped', type(e).__name__, str(e)[:120], hex(n.R[24]))
            raise
        n.halted = None
        if low is None:
            self.fail('the build does not come back', hex(n.R[24]))
            raise RuntimeError('no way back: %s PC %04X SP %04X slots %s' % (self.at, n.R[24], n.R[12], n.slots))
        tn = n.now() - t0
        n.flush()
        self.c['T ' + kind] += int(tn)
        self.c['T of the original ' + kind] += int(to)
        self.c['most T ' + kind] = max(self.c['most T ' + kind], int(tn))
        self.c['events ' + kind] += 1
        if kind == 'o':
            self.waits.append((self.at[2], int(tn / T_LINE)))
        self.state = bytes(n.pages[4][lo:lo + rl.NSTATE])
        self.speed = n.nr[7] & 3                                # not-address: the register's speed bits
        dead = DEAD[kind]
        diff = [k for k in hooklib.CMP_R if k not in dead and o.R[k] != n.R[k]]
        if diff == [15]:
            self.fail('R differs %s' % kind, (n.R[15] - o.R[15]) & 127)
        elif diff:
            self.fail('registers differ', diff, [o.R[k] for k in diff], [n.R[k] for k in diff])
        if o.R[26] != n.R[26]:
            self.fail('interrupts differ', o.R[26], n.R[26])
        if n.slots != o.slots or n.o7 != o.o7:
            self.fail('memory slots differ', n.slots, o.slots)
        if n.nr[7] & 3 != (3 if kind == 'o' else 0):            # not-address: from a scene's load to its first change of screens the game runs at 28 MHz
            self.fail('speed not given back', kind, n.nr[7])
        if sp - low > under(n):
            self.fail('stack too deep', sp - low)
        if n.c['upload into a shown pattern!']:
            self.fail('a pattern on show was changed', n.c.pop('upload into a shown pattern!'))
        for b in n.bad:
            self.fail('not allowed: ' + b)
        if n.card.bad:
            self.fail('card', n.card.bad[:2])
            n.card.bad.clear()
        extra = {p for p in n.touched if p > 15} - set(range(80, 86)) - set(range(48, 80)) - {26, 86, 87} - ({20, 21, 90} if has_music(n) else set())
        if extra:
            self.fail('pages of the build changed', sorted(extra))
        self.memory(kind, pages, o, n, sp, o7)
        bad = n.pages[4][lo + rl.V_BAD]
        if bad:
            if self.crowded:
                self.c['lists with something left out (the pictures say what)'] += 1
            else:
                self.fail('sprites or patterns too many', bad)
            self.state = self.state[:rl.V_BAD] + b'\0' + self.state[rl.V_BAD + 1:]
        return o, n

    def sites_of(self, p):
        if not hasattr(self, '_s'):
            self._s = {4: [], 5: []}
            for (q, i), v in self.sites.items():
                self._s[q].append((i, v))
        return self._s.get(p, ())

    def memory(self, kind, pages, o, n, sp, o7):
        hidden = 10 if pages[4][rl.SHOWN & 0x1FFF] & 8 else 14  # not-address: the two screens' pages
        lo = rl.STV - 0x8000                                    # not-address: where bank 2 stands
        for p in range(16):
            if o.pages[p] == n.pages[p]:
                continue
            a, b = np.frombuffer(bytes(o.pages[p]), np.uint8), np.frombuffer(bytes(n.pages[p]), np.uint8)
            for i in np.flatnonzero(a != b):
                i = int(i)
                if (p, i) in self.sites or p == 4 and (lo <= i < lo + rl.NSTATE or 0 < sp - 0x8000 - i <= under(n)) or by_music(n, p, i, a[i], b[i]):        # not-address: where bank 2 stands
                    continue
                if kind in 'lbk' and (p == hidden and i < 0x1800 and b[i] == pages[p][i] or rl.in_plots(p, i)):        # not-address: a figure's dots
                    continue
                self.fail('memory differs %s' % kind, p, hex(i), int(a[i]), int(b[i]))
                break

    # ---- pictures ----
    def compare(self, got, want, kind, dimmed, what):
        """got: what the Next shows. A dot of colour A of one kind must show one and the same near colour everywhere"""
        k = kind.astype(np.int64) << 32 | want.astype(np.int64) << 16 | got
        faults = 0
        full = self.crowded and sum(1 for a in self.n.attrs if a[3] & 0x80) == 128                                       # not-address: every sprite of the Next in use
        for v, at, num in zip(*np.unique(k, return_index=True, return_counts=True)):
            v = int(v)
            kd, w, g = v >> 32, v >> 16 & 0xFFFF, v & 0xFFFF
            name = self.name(kd)
            if name == 'mark':
                ok = (g >> 6 >= 5 and g >> 3 & 7 >= 3) if w else g >> 6 <= 2
                if dimmed:
                    ok = True
            else:
                e = dim(w) if dimmed and kd != 255 else w
                near = max(abs((e >> s & 7) - (g >> s & 7)) for s in (0, 3, 6))
                first = self.shade.setdefault((name, w, dimmed and kd != 255), g)
                ok = near <= (0 if kd == 0 or kd == 255 or name == 'boss' else 2) or e == 0x1C7 and near <= 1      # not-address: Layer 2's see-through colour has a neighbour
                ok = ok and g == first and (g != 0 or e == 0)   # one shade shows as one colour everywhere, and only black as black
            if not ok and full and name == 'blast':              # the last in the list: the one thing that may give way
                self.c['dots of the blast left out, all 128 sprites in use'] += int(num)
            elif not ok:
                faults += int(num)
                if len(self.ex.get(what, ())) < 5:
                    self.ex.setdefault(what, []).append((self.at, name, 'x %d y %d' % (at % 256, at // 256), 'wants %03o shows %03o' % (w, g), int(num)))
        if faults:
            self.c[what + '!'] += 1
        return faults

    def name(self, k):
        if k == 0:
            return 'scenery'
        if k == 255:
            return 'panel'
        return next(n for n, i in self.painter.kinds.items() if i == k)

    def dissolving(self, got, mask, k):
        want = np.where(mask, self.want, 0)
        want[LINES:] = self.want[LINES:]
        self.c['steps of dissolves looked at'] += 1
        bad = int((want != got).sum())
        if bad:
            ys, xs = np.nonzero(want != got)
            self.fail('a dissolving picture differs', k, bad, 'x %d-%d y %d-%d' % (xs.min(), xs.max(), ys.min(), ys.max()))

    def covered(self, kind):
        """The original's own picture. Every dot its figures change must be explained: lit by the drawing of a figure the second painter has at
        that place, or black in that drawing's mask. And every one it lights lies under or beside a painted figure"""
        a, b = rl.screen_bits(self.before), rl.screen_bits(self.after)
        d = a != b
        d[LINES:] = False
        self.c['dots the original\'s figures light'] += int((d & b).sum())
        self.c['dots the original\'s figures blacken'] += int((d & ~b).sum())
        own = self.painter.original(a)
        for what, w in (('lit', b & ~own), ('black', own & ~b)):
            if w[:LINES].any():
                ys, xs = np.nonzero(w[:LINES])
                self.fail('a %s dot of the original no figure explains' % what, len(xs), 'x %d-%d y %d-%d' % (xs.min(), xs.max(), ys.min(), ys.max()))
        on = np.pad(kind > 0, 4)                                # four dots: a painted figure is not the game's dot for dot
        near = np.zeros((192, 256), bool)
        for y in range(9):
            for x in range(9):
                near |= on[y:y + 192, x:x + 256]
        return int((d & b & ~near).sum())

    def go(self, events, painter, say=None):
        self.painter = painter
        n = self.n
        self.before = self.after = None
        for e in events:
            kind, frame, R, o7, pages = e
            hidden = 10 if pages[4][rl.SHOWN & 0x1FFF] & 8 else 14                      # not-address: the two screens' pages
            if kind == 'o':
                self.figures_at, self.before = None, None
            if kind == 'l':
                self.figures_at = [bytes(q) if p in (4, 5, 10) else None for p, q in enumerate(pages)]
                self.before = bytes(pages[hidden])
            self.event(*e)
            if kind == 'l':
                self.after = bytes(self.o.pages[hidden])        # with the figures the original has drawn from the same state
            if kind == 'c':
                self.shown(pages)
            elif kind == 'f':
                self.gone(pages)
            if say:
                say(self, e)
        return self.c

    def shown(self, pages):
        """After a change of screens"""
        n = self.n
        first = self.figures_at is None                         # a scene's first change of screens comes before its first figures
        self.c['... the first of a scene'] += first
        q = list(self.figures_at or pages)
        q[10] = bytes(pages[10])                                # the panel is the one on show now
        want, kind = self.painter.paint(q, first)
        dimmed = not pages[10][0x1800] & 0x40                   # not-address: the play area's bright bit
        got = n.picture(n.pages[10])
        self.c['pictures compared'] += 1
        self.c['... dimmed'] += dimmed
        self.c['most sprites'] = max(self.c['most sprites'], sum(1 for a in n.attrs if a[3] & 0x80))
        self.c['most sprites on a line'] = max(self.c['most sprites on a line'], n.line_load())
        self.faults = self.compare(got, want, kind, dimmed, 'the picture differs')
        lost = not first and self.covered(kind)
        if lost:
            self.fail('a figure of the original without a painted one', lost)
        self.want = got
        self.last = got, want, kind

    def gone(self, pages):
        n = self.n
        got = n.picture(n.pages[14 if n.pages[4][rl.SHOWN & 0x1FFF] & 8 else 10])       # not-address: the two screens' pages
        if got[:LINES].any():
            self.fail('something stays after the dissolve', int((got[:LINES] != 0).sum()))
        if self.want is not None and (got[LINES:] != self.want[LINES:]).any():
            self.fail('the panel changed in the dissolve')
        self.want = None


# ---- crowded scenes: more on the screen than the recording ever shows ----
SLOTS = {'player1': (1, 0, 3, 4), 'player2': (1, 0, 3, 4), 'small': (10, 11, 3, 4), 'wand1': (1, 0, 3, 4), 'wand2': (1, 0, 3, 4), 'enemies': (5, 13, 3, 4),
         'ball1': (1, 0, 2, 5), 'ball2': (1, 0, 2, 5), 'swing1': (1, 0, 2, 5), 'swing2': (1, 0, 2, 5), 'ladder1': (1, 0, 2, 4), 'ladder2': (1, 0, 2, 4),
         'blast': (1, 0, 0, 3)}                                 # not-address: how many, how far apart, which byte says it is there, the bytes a picture needs
LIKE = {'player2': 'player1', 'wand2': 'wand1', 'ball2': 'ball1', 'swing2': 'swing1', 'ladder2': 'ladder1'}


def pools(events):
    """{record: [its bytes, pass after pass, while it is there]} from recorded passes"""
    out = collections.defaultdict(list)
    for kind, _, _, _, pages in events:
        if kind == 'l':
            b2 = pages[4] + pages[5]
            for name, (n, step, on, size) in SLOTS.items():
                a = S('local.rec.' + name) - 0x8000             # not-address: where bank 2 stands
                for i in range(n):
                    r = b2[a + i * step:a + i * step + size]
                    if r[on] and (name == 'blast' or r[0]):
                        out[name].append(r)
    return out


def crowd(events, pool, anywhere, seed=1, long_ladders=False):
    """The recorded passes with every record in use: its own, or one from another moment (the pool of the scene; what the scene never has: from
    anywhere), each going on in time as it did there, so that the pictures change as fast as the game's"""
    import random
    rnd = random.Random(seed)
    at = {(name, i): rnd.randrange(1 << 20) for name, (n, _, _, _) in SLOTS.items() for i in range(n)}
    t = 0
    for e in events:
        kind, frame, R, o7, pages = e
        if kind == 'l':
            t += 1
            b2 = bytearray(pages[4] + pages[5])
            for name, (n, step, on, size) in SLOTS.items():
                src = LIKE.get(name, name)
                q = pool.get(src) or pool.get(name) or (anywhere.get(src) if name != 'enemies' else None)
                if not q:
                    continue
                for i in range(n):
                    a = S('local.rec.' + name) - 0x8000 + i * step                  # not-address: where bank 2 stands
                    if b2[a + on] and (name == 'blast' or b2[a]):
                        continue
                    r = bytearray(q[(at[name, i] + t) % len(q)])
                    if name == 'player2' and r[2] < 23:                             # not-address: the second girl's pictures follow the first one's
                        r[2] += 25                                                  # not-address: the second girl begins 25 pictures later
                    if name[:6] == 'ladder' and long_ladders:
                        r[0], r[3] = 4, 22                                          # not-address: the whole height
                    b2[a:a + size] = r
            pages = pages[:4] + [bytes(b2[:PAGE]), bytes(b2[PAGE:])] + pages[6:]
        elif kind in 'nof':
            if kind != 'o':
                continue
        yield kind, frame, R, o7, pages


def lower(events):
    """The recorded passes with every figure of the game's lowest floor eight lines further down, over the panel"""
    for kind, frame, R, o7, pages in events:
        if kind == 'l':
            b2 = bytearray(pages[4] + pages[5])
            for name in ('player1', 'enemies'):
                n, step, on, _ = SLOTS[name]
                for i in range(n):
                    a = S('local.rec.' + name) - 0x8000 + i * step                  # not-address: where bank 2 stands
                    if b2[a + on] and 140 < b2[a] <= 192:                           # not-address: lines
                        b2[a] = 192                                                 # not-address: line 160 to 183
            pages = pages[:4] + [bytes(b2[:PAGE]), bytes(b2[PAGE:])] + pages[6:]
        elif kind in 'nf':
            continue
        yield kind, frame, R, o7, pages


def png(a, path, scale=2):
    from PIL import Image
    v = np.stack([a >> 6, a >> 3 & 7, a & 7], 2) * 255 // 7
    Image.fromarray(np.repeat(np.repeat(v.astype(np.uint8), scale, 0), scale, 1)).save(path)


def report(r, name):
    out = ['%s: %s' % (name, 'OK' if not any(k.endswith('!') for k in r.c) else 'FAULTS')]
    out += ['  file %s  MD5 %s' % (os.path.basename(k), v) for k, v in r.md5.items()]
    out += ['  %s: %s' % (k, v) for k, v in sorted(r.c.items())]
    out += ['  %s: %s' % (k, x) for k, v in r.ex.items() for x in v]
    return '\n'.join(out)


# ---- broken builds ----
def _swap(page, a, b, n):
    page[a:a + n], page[b:b + n] = page[b:b + n], page[a:a + n]


def _bytes(page, old, new, nth=0):
    """The nth place of old in a page becomes new"""
    at = -1
    for _ in range(nth + 1):
        at = page.index(bytes.fromhex(old), at + 1)
    page[at:at + len(new) // 2] = bytes.fromhex(new)


HOOKS, CODE, TABLES, PATTERNS, KIT, BAR, SHADES = (0xFF, 1), 87, 27, 28, 40, 41, 42           # not-address: pages


TSLOT = 0x6000                                                  # not-address: where the tables stand while they are read


def _entry(t, n, k, d):
    """Byte k of picture n's entry in the tables, plus d"""
    a = (t[2 * n] | t[2 * n + 1] << 8) - TSLOT
    t[a + k] = t[a + k] + d & 255


def _dot(p):
    """A dot of the first flower"""
    t = p[TABLES][0x480] | (p[TABLES][0x481] & 3) << 8          # not-address: its tile
    a = (t & 63) * 128 + 100                                    # not-address: 64 tiles a page, a line near its foot
    q = p[PATTERNS + (t >> 6)]
    q[next(i for i in range(a, a + 28) if q[i] & 15)] ^= 1


def _darkest(p, offset):
    """The colour number of a sprite palette offset that is nearest to black"""
    at = 0x200 + 32 * offset                                    # not-address: C_SPR in the colours' page
    return min(range(1, 16), key=lambda i: p[SHADES][at + 2 * i] * 2 + (p[SHADES][at + 2 * i + 1] & 1) or -1)


def _shape(p, pictures, change):
    """change(16 x 16 numbers, the darkest one) on every tile of these pictures"""
    t, done = p[TABLES], set()
    for n in pictures:
        a = (t[2 * n] | t[2 * n + 1] << 8) - TSLOT
        for i in range(t[a + 1]):
            tile = t[a + 4 + 4 * i] | (t[a + 5 + 4 * i] & 3) << 8
            if tile in done:
                continue
            done.add(tile)
            page, at = p[PATTERNS + (tile >> 6)], (tile & 63) * 128                                     # not-address: 64 tiles a page
            q = np.frombuffer(bytes(page[at:at + 128]), np.uint8)
            q = np.stack([q >> 4, q & 15], 1).reshape(16, 16).copy()
            change(q, _darkest(p, t[a] >> 4))
            q = q.reshape(128, 2)
            page[at:at + 128] = bytes((q[:, 0] << 4 | q[:, 1]).astype(np.uint8))


def _hole(q, black):
    c = q[6:10, 6:10]
    c[c > 0] = black


def _gap(q, black):
    q[6:10, 6:10] = 0


def _mask_up(q, black):
    on = q > 0
    up = np.vstack([on[1:], on[:1] & False])
    q[:] = np.where(up, np.where(on, q, black), 0)


def _box(q, black):
    q[q == 0] = black


def _later(page, at, wide):
    """4 x 4 black dots in a Layer 2 picture, once the scene has been loaded"""
    def broken(n):
        black = int(np.argmin(np.where(n.pal[1] == 0, -1, n.pal[1])))                                   # not-address: Layer 2's colours
        for y in range(4):
            n.pages[page][at + wide * y:at + wide * y + 4] = bytes([black]) * 4
    return lambda p: broken


def _masks_up(painter):
    painter.own = {k: (i, np.vstack([m[1:], m[:1] & False])) for k, (i, m) in painter.own.items()}


# name -> (scene load it is looked for in, what is broken in the pages of the started build)
FAULTS = {
    'two phases of a flower exchanged': (0, lambda p: _swap(p[TABLES], 0x480, 0x482, 2)),
    'one tile of the girl a dot lower': (0, lambda p: [_entry(p[TABLES], n, 3, 1) for n in range(25)]),
    'an enemy looks the other way': (0, lambda p: [_entry(p[TABLES], n, 5, 8 if p[TABLES][(p[TABLES][2 * n] | p[TABLES][2 * n + 1] << 8) - TSLOT + 5] & 8 == 0 else -8) for n in range(84, 90)]),
    'one dot of a pattern': (0, _dot),
    'one colour of the scenery': (0, lambda p: 'palette'),
    'platforms of the wrong kind': (0, lambda p: _swap(p[KIT], 0x600, 0x700, 256)),
    'two digits of the panel exchanged': (0, lambda p: _swap(p[BAR], 0x1040, 0x1080, 64)),
    'the panel is not drawn again': (0, lambda p: _bytes(p[CODE], 'BE2018', 'BE2000')),
    'R one too many after the figures': (0, lambda p: _bytes(p[HOOKS], '3E53CD', '3E54CD')),
    'the dimmed colours never come': (0, lambda p: _bytes(p[HOOKS], '3E2CED9243', '3E20ED9243')),
    'a black hole of 4 x 4 in the girl': (0, lambda p: _shape(p, range(25), _hole)),
    'an open hole of 4 x 4 in the girl': (0, lambda p: _shape(p, range(25), _gap)),
    'the girl\'s mask one line too high': (0, lambda p: _shape(p, range(25), _mask_up)),
    'a black box round the girl': (0, lambda p: _shape(p, range(25), _box)),
    'a black hole of 4 x 4 in an enemy': (0, lambda p: _shape(p, range(84, 84 + 20 * 10), _hole)),
    'a black hole of 4 x 4 in the scenery': (0, _later(48, 256 * 20 + 100, 256)),
    'a black hole of 4 x 4 in the whale': (12, _later(66, 256 * 24 + 60, 256)),
    'the second painter takes the game\'s masks one line too high': (0, lambda p: 'painter', None, _masks_up),
    'sprites over the panel': (0, lambda p: 'clip', lower, None),
    'the dissolve does not start': (0, lambda p: _bytes(p[HOOKS], 'FE03CC', 'FE04CC')),
    'the screen is not given back after the dissolve': (0, lambda p: _bytes(p[CODE], '1AA612', '1AA600')),
    'DE lost at the change of screens': (0, lambda p: _bytes(p[HOOKS], 'E1D13E7A', 'E1F13E7A')),
    'the crocodiles do not move': (3, lambda p: _bytes(p[HOOKS], 'D9ED915057CD', 'D9ED9150573A')),
    'the boss leaves its old place as it is': (12, lambda p: _bytes(p[CODE], 'CBC8', '0000')),
    'a line of the boss is missing': (29, lambda p: p[TABLES].__setitem__(0x4D0 + 8 * 8 + 3, 77)),
    'the elephant two dots to the left': (29, lambda p: [p[TABLES].__setitem__(0x4D0 + 8 * n + 4, p[TABLES][0x4D0 + 8 * n + 4] + 254 & 255) for n in (9, 10, 11)]),
    'the platforms before the elephant are missing': (29, lambda p: _bytes(p[HOOKS], 'FE1DCC', 'FE1ECC')),
}


def fault(name, nex, pack, z80, ev, folder, most=700):
    scene, breaks, way, eye = (FAULTS[name] + (None, None))[:4]
    seen, late = [], []

    def change(n, when):
        if when != 'started':
            return
        before = {k: bytes(v) for k, v in n.pages.items()}
        what = breaks(n.pages)
        if what == 'palette':
            n.pal[1, 40] ^= 0x40                                # not-address: a bit of green or red
        elif what == 'clip':
            n.clips[0x19][3] = 191                              # not-address: a clip window down to the last line
        elif callable(what):
            late.append(what)
        elif what != 'painter' and all(bytes(v) == before.get(k) for k, v in n.pages.items()):
            raise ValueError('the fault changed nothing: ' + name)
    r = Run(nex, pack, z80, change)
    events = way(ev(scene, scene)) if way else ev(scene, scene)
    first = next(ev(scene, scene))
    painter = Painter(folder, {k: first[4][2 * k] + first[4][2 * k + 1] for k in range(8)})

    if eye:
        eye(painter)

    class Found(Exception):
        pass
    count = [0]

    def say(r, e):
        count[0] += 1
        if e[0] == 'o' and late:
            before = {k: bytes(v) for k, v in r.n.pages.items()}
            late.pop()(r.n)
            if all(bytes(v) == before[k] for k, v in r.n.pages.items()):
                raise ValueError('the fault changed nothing: ' + name)
        bad = [k for k in r.c if k.endswith('!')]
        if bad:
            seen.extend(bad)
            raise Found
    try:
        r.go(events, painter, say)
    except Found:
        pass
    except ValueError:
        raise
    except Exception as e:
        seen.append('%s: %s' % (type(e).__name__, str(e)[:60]))
    return seen, count[0]


def main(argv):
    if argv[0] == 'record':
        print(record(argv[1], argv[2]))
        return 0
    if argv[0] == 'run':
        ev = Events(argv[3])
        a, b = (int(x) for x in argv[5:7]) if len(argv) > 6 else (0, len(ev.loads) - 1)
        r = Run(argv[1], argv[2], argv[4])
        first = next(ev(a, a))
        painter = Painter(rp.folder(), {k: first[4][2 * k] + first[4][2 * k + 1] for k in range(8)})
        r.go(ev(a, b), painter)
        print(report(r, 'scene loads %d to %d' % (a, b)))
        return any(k.endswith('!') for k in r.c)
    if argv[0] == 'faults':
        ev, missed, ran = Events(argv[3]), 0, 0
        for f in argv[1:3] + argv[4:5]:
            with open(f, 'rb') as h:
                print('  file %s  MD5 %s' % (os.path.basename(f), hashlib.md5(h.read()).hexdigest()))
        for name in FAULTS:
            if len(argv) > 5 and not any(a in name for a in argv[5:]):
                continue
            seen, n = fault(name, argv[1], argv[2], argv[4], ev, rp.folder())
            missed += not seen
            ran += 1
            print('%s  %-50s after %5d events: %s' % ('found ' if seen else 'MISSED', name, n, '; '.join(seen)), flush=True)
        print('%d faults planted, %d missed' % (ran, missed))
        return missed
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
