"""Rod-Land, "Painted scenery": the check of the pages (title, controls, keys, story, bonus, game over, names, scores, ending; games/rod_land.md).

    python -m nexclash.rod_land_pages_check run BUILD.nex PACK.nxb GAME.z80 PART [PICTURES]     one part of the pages (PARTS), a picture of each page into PICTURES
    python -m nexclash.rod_land_pages_check faults BUILD.nex PACK.nxb GAME.z80 [WORD ...]       broken builds: each must be found
A PART with " / damaged" behind it: the pack's pages are damaged on the card, and the game must show its own instead. " / ear": the tape input is high.

Two machines run the game's own code side by side from the game file on: the original on a 128K, and the build on a Next, started by its own set-up
with the pack on a model card. Both have the interrupt where the beam puts it, and the same keys. At the same places of the game's code (a letter
typed, a wait, a step of a dissolve or of the curtain, a frame of the counting pages) their memory and registers must be equal, and the build's
picture is compared with what belongs there. That comes from the original run alone: which cells its printers wrote, which figures its plotters
drew, what its dissolve takes from a full screen; and from the paintings. Which painting stands on a page with a picture is found by looking which
of the painter's references is the original's own picture.
"""
import collections
import hashlib
import os
import sys

import numpy as np

from . import rod_land as rl, rod_land_painted as rp, rod_land_painted_check as ck
from .rod_land_painted_check import PAGE, S

AT = lambda n: S('local.at.page.' + n)                          # noqa: E731
IFF, IVEC, PC, SP, TS = 26, 14, 24, 12, 25                      # not-address: the simulator's registers
INT = 248                                                       # not-address: the 128K's line of the interrupt
EACH = {AT('letter'): 'letter', S('local.dissolve.step'): 'step', AT('curtain'): 'curtain', AT('clear.frame'): 'clear', AT('extra.frame'): 'extra',
        AT('flash'): 'flash', AT('flash.white'): 'flash white',
        S('local.scene.load'): 'load', S('local.scene.load') + 6: 'loaded', AT('loop'): 'pass', S('local.dissolve.entry'): 'fade'}
LOOPS = {AT('wait'): ('wait', (1,)), AT('title'): ('title', (1, 20, 40)), AT('controls'): ('controls', (1, 40)), AT('key'): ('key', (1,)), AT('clear.wait'): ('clear wait', (1,)),
         AT('extra.wait'): ('extra wait', (1,)), AT('over.wait'): ('over', (1,)), AT('credits.wait'): ('credits', (1,)), AT('end.wait'): ('end', (1,)),
         AT('over.key'): ('over key', (1,))}
PRINTS = (AT('cell'), AT('typed'))
ZERO = (AT('loop'), AT('flash'), AT('flash.white'))             # in bank 0; the other places from 0xC000 on are in bank 3
PLOT24, PLOT16, MUSIC, CLEAR = S('plotter.entry'), S('local.plotter16.entry'), S('local.page.music.play'), S('local.page.clear')
ENTRIES = dict(enumerate(('title', 'page', 'rods', 'shoes', 'fight', 'fairy', 'controls')))                # the pack's pages, by the painter's names
ENTRIES.update(enumerate(rp.STORIES + (rp.END,), rp.E_STORY))
ISR, TUNE = S('local.data.page.isr') & 0x1FFF, 0x8CC2         # not-address: a page's bytes; the game's interrupt of the pages with music
SEED = (0x1150, 0x1151)                                         # not-address: 0xB150, the operand of the random number
KEYS = {k: (r, b) for r, row in enumerate(('^ZXCV', 'ASDFG', 'QWERT', '12345', '09876', 'POIUY', '\nLKJH', ' _MNB')) for b, k in enumerate(row)}
# the design's letters: green, gold (the painted letters' own), rose, white, each in four shades from the head of a letter to its foot
INKS = {4: (0o675, 0o473, 0o270, 0o150), 5: (0o775, 0o760, 0o740, 0o620), 6: (0o775, 0o765, 0o743, 0o633), 7: (0o777, 0o777, 0o667, 0o557)}       # not-address: colours
FLAT = {1: 0o347, 2: 0o723, 3: 0o737}                           # not-address: colours of the blinking FREEPLAY
WHITE_ROWS = (15, 21)                                           # not-address: text rows of the makers' two drawings
DIM_FROM = ((78, 6), (82, 5), (86, 4), (90, 3), (192, 0))       # not-address: the title under the controls: from this line eighths of its light
USUAL = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)               # not-address: the Next's own sixteen colours


class Player(ck.Machine):
    """A machine with the interrupt, the keys and an ear for the game's printers and plotters"""
    each, zero, roll = EACH, ZERO, None                         # where go() stops; which of these places are in bank 0; the game's one LD A,R
    idle = 0xBF                                                 # not-address: port 0xFE with no key: the tape's bit clear, as a Next has it

    def __init__(self, rom, card=None):
        ck.Machine.__init__(self, rom, card)
        self.sim.int_active = 0                                 # the simulator's own frames are not this machine's: go() does what an interrupt does to LD A,I
        self.pal[0, :32] = [v << 1 | (v & 3 != 0) for v in USUAL * 2]
        self.trail = set()                                      # where they drew: the bonus page's letters leave every one of their steps on the original's screen
        self.into_rom = 0                                       # times a write into the ROM was undone
        self.plots = 0                                          # pictures the game's plotters drew
        self.sung = 0                                           # frames in which the game's interrupt plays the tune
        self.key_down, self.reads, self.frames, self.lost, self.steps = None, 0, 0, 0, 0
        self.cells, self.drawn, self.turns, self.dark = {}, [], collections.Counter(), None
        self.due, self.back, self.rolls = None, None, 0

    def set_speed(self, s):
        ck.Machine.set_speed(self, s)
        self.due = None

    def press(self, k, reads=4):
        self.key_down, self.reads = KEYS[k], reads

    def read_port(self, regs, port):
        if port & 1 == 0:
            if self.key_down and not port >> 8 & 1 << self.key_down[0]:
                self.reads -= 1
                b = 1 << self.key_down[1]
                if not self.reads:
                    self.key_down = None
                return self.idle & ~b
            return self.idle
        if port & 0xFF == 0x1F:                                 # not-address: a joystick at rest
            return 0
        return ck.Machine.read_port(self, regs, port)

    def next_frame(self):
        """The simulator's T at which the beam comes to the interrupt's line"""
        w = self.t_line * self.lines
        self.due = self.R[TS] + (w - (self.now() - INT * self.t_line) % w) * self._mult()

    def hard_rom(self):
        """The game's plotters write over the edge of the screen into the ROM: nothing happens there"""
        for s in (0, 1):
            if self.slots[s] == 0xFF and self.m[s * PAGE:(s + 1) * PAGE] != self.pages[0xFF, s]:                       # not-address: the ROM in a slot
                self.m[s * PAGE:(s + 1) * PAGE] = self.pages[0xFF, s]
                self.into_rom += 1

    def interrupt(self):
        r, m = self.R, self.m
        self.hard_rom()
        self.frames += 1
        self.sung += self.pages[4][ISR] == TUNE & 255 and self.pages[4][ISR + 1] == TUNE >> 8
        self.due = None
        if not r[IFF]:
            self.lost += 1
            if self.dark:
                self.dark(self)
            return
        a = r[IVEC] << 8 | 0xFF                                 # not-address: IM 2
        to = m[a] | m[a + 1] << 8
        r[SP] -= 2
        m[r[SP]], m[r[SP] + 1] = r[PC] & 255, r[PC] >> 8
        r[PC], r[IFF] = to, 0

    def go(self, limit=20000000):
        """To the next place that counts -> its name"""
        sim = self.sim
        r, ops, m = sim.registers, sim.opcodes, sim.memory
        first = True
        here = lambda pc: pc < 0xC000 or self.slots[6] == (0 if pc in self.zero else 6)       # noqa: E731  # not-address: where the 128K pages its banks
        for _ in range(limit):
            pc = r[PC]
            if self.back and pc == self.back[0] and r[SP] == self.back[1]:
                self.back = None                                # the dissolve has come back to its caller
                self.turns.clear()
                return 'gone'
            if not first:
                if pc in self.each and here(pc):
                    if self.each[pc] == 'fade':
                        self.back = m[r[SP]] | m[r[SP] + 1] << 8, r[SP] + 2
                    if self.turns['last'] != pc:
                        self.turns.clear()
                    return self.each[pc]
                if pc in LOOPS and here(pc):
                    n, at = LOOPS[pc]
                    if self.turns['last'] != pc:
                        self.turns.clear()
                        self.turns['last'] = pc
                    self.turns[pc] += 1
                    if self.turns[pc] in at:
                        return n
            first = False
            if pc in PRINTS and here(pc):
                self.turns.clear()
                self.cells[r[6] << 8 | r[7]] = 1                # not-address: HL
            elif pc == PLOT24 or pc == PLOT16:
                self.plots += 1
                a = r[8] << 8 | r[9]                            # not-address: IX
                self.trail.add((m[a + 1], m[a]))
                self.drawn = [d for d in self.drawn if d[0] == 'P' or pc == PLOT24 or d[2] != m[a + 1]] + [('P' if pc == PLOT24 else 'S', m[a], m[a + 1], m[a + 2])]
            elif pc == MUSIC:
                self.steps += 1
            elif pc == self.roll:                               # R counts instructions, and the build has others: both machines get the same number
                self.rolls += 1
                r[15] = self.rolls * 37 & 0x7F                  # not-address: R; any numbers
            elif pc == CLEAR and here(pc):
                self.cells, self.drawn, self.trail = {}, [], set()
            op = m[pc]
            if op == 0x76:                                      # not-address: HALT
                if not r[IFF]:
                    raise RuntimeError('HALT with interrupts off at %04X' % pc)
                if self.due is None or r[TS] < self.due:        # else one waits since the EI before
                    self.next_frame()
                    r[TS] = int(self.due) + 1
                r[PC] = pc + 1
                self.interrupt()
                continue
            if pc == 8 and self.nr[0x0A] & 0x10 and self.card:  # not-address: RST 8 with the card's ROM
                self.card.rst8(r, m, {**self.nr, 0x50: self.slots[0], 0x51: self.slots[1]})              # not-address: NextReg numbers
                continue
            ops[op]()
            if self.due is None:
                self.next_frame()
            elif r[TS] >= self.due and op != 0xFB:              # not-address: EI: the instruction behind it comes first
                if op == 0xED and m[pc + 1] in (0x57, 0x5F) and r[IFF]:             # not-address: LD A,I and LD A,R: an interrupt at their end makes them say "off"
                    r[1] &= 0xFB                                # not-address: P/V
                self.interrupt()
        raise RuntimeError('nothing more happens at %04X, slots %s, stack %s, frame %d' % (r[PC], self.slots, ' '.join('%04X' % (m[r[SP] + i] | m[r[SP] + i + 1] << 8) for i in range(0, 12, 2)), self.frames))

    def screen(self):
        """The page of the screen on show"""
        return bytes(self.pages[14 if self.o7 & 8 else 10])     # not-address: banks 7 and 5


def coloured(screen):
    """The game's screen as a Spectrum shows it: 192 x 256 colours"""
    at = np.repeat(np.repeat(np.frombuffer(screen[0x1800:0x1B00], np.uint8).reshape(24, 32), 8, 0), 8, 1)                   # not-address: the colours
    u = np.array([v << 1 | (v & 3 != 0) for v in USUAL])
    return np.where(rl.screen_bits(screen), u[at & 7 | at >> 3 & 8], u[at >> 3 & 15])


class Book:
    """The pages as the painter has them"""

    def __init__(self, folder):
        at = os.path.join(folder, 'pages')
        P = lambda n: rp.blocks('%s/returned/%s.png' % (at, n), 6)              # noqa: E731
        whole = lambda n: n + '_whole' if os.path.exists('%s/refs/%s_whole.png' % (at, n)) else n       # noqa: E731  # one reference was taken in the middle of a dissolve
        R = lambda n: rp.blocks('%s/refs/%s.png' % (at, whole(n)), 6) > 0       # noqa: E731
        self.back, self.frame, self.title = P('page'), P('story'), P('title')
        self.ref = {}
        for n in sorted(os.listdir(at + '/refs')):
            n = n[:-4]
            if n in ('font', 'title', 'rods_page') or not os.path.exists('%s/returned/%s.png' % (at, n)):
                continue
            self.ref[n] = R(n), P(n)
        f = rp.blocks(at + '/returned/font.png', 8)
        rows = [{int(v) for y in range(l, f.shape[0], 9) for v in f[y] if v >= 0} for l in range(9)]
        self.font_rows = rows
        self.used = collections.Counter()

    def picture(self, screen):
        """The original's page with a picture -> (name, 192 x 256): the reference that is the same dots at some place"""
        ways = coloured(screen) > 0, rl.screen_bits(screen)
        best = None
        for n, (ref, paint) in self.ref.items():
            h, w = ref.shape
            for y in range(0, 24 if h < 192 else 1, 1):         # not-address: lines looked at
                for x in range(0, 256 - w + 1, 8):
                    for b in ways:
                        q = b[y:y + h, x:x + w]
                        if q.shape == ref.shape:
                            d = int((q != ref).sum())
                            if best is None or d < best[0]:
                                best = d, n, x, y
        d, n, x, y = best
        if d > 40 * 1:                                          # not-address: dots
            raise ValueError('no reference is this picture: the nearest, %s, differs in %d dots' % (n, d))
        ref, paint = self.ref[n]
        framed = ref.shape == (96, 192)                         # not-address: a story's picture
        a = self.frame.copy() if framed else np.zeros((192, 256), np.int32)
        h, w = paint.shape
        a[y:y + h, x:x + w] = np.where(paint < 0, 0, paint)
        self.used[n] = max(self.used[n], d)                     # dots in which the painter's reference is not the game's picture
        return n, a

    def controls(self):
        a = self.title.copy()
        for (y, k), (e, _) in zip(DIM_FROM, DIM_FROM[1:]):
            for l in range(y, e):
                a[l] = [int((v >> 6) * k / 8 + .5) << 6 | int((v >> 3 & 7) * k / 8 + .5) << 3 | int((v & 7) * k / 8 + .5) for v in a[l]]
        return a


def letters(screen, cells, plain):
    """The game's own letters: (which dots, their colours) from the cells its printers wrote. plain: the makers' drawings stay as they are"""
    bits, on, want = rl.screen_bits(screen), np.zeros((192, 256), bool), np.zeros((192, 256), np.int32)
    todo = {((a >> 11 & 3) * 8 + (a >> 5 & 7), a & 31) for a in cells}          # not-address: a screen address: row, column
    if plain:
        todo |= {(r, c) for r in range(*WHITE_ROWS) for c in range(32)}
    for r, c in todo:
        ink = screen[0x1800 + 32 * r + c] & 7                   # not-address: the colours
        if not ink:
            continue
        for l in range(8):
            y = 8 * r + l
            v = FLAT[ink] if ink < 4 else 0o777 if plain and WHITE_ROWS[0] <= r < WHITE_ROWS[1] else INKS[ink][(l - 1 & 7) // 2]          # not-address: white
            q = bits[y, 8 * c:8 * c + 8]
            on[y, 8 * c:8 * c + 8] |= q
            want[y, 8 * c:8 * c + 8][q] = v
    return on, want


class Duo:
    """The original and the build side by side"""

    def __init__(self, nex, pack, z80, folder, change=None, pictures=None, idle=None, damaged=()):
        from . import nxb, z80tonex
        self.own = {ENTRIES[k] for k in damaged}

        def change2(n, when):
            if when == 'build' and damaged:
                (name, data), = n.card.files.items()
                data = bytearray(data)
                for k in damaged:
                    off, length, _ = nxb.find(data, nxb.key(1, k))
                    data[off + length // 2] ^= 0x10             # not-address: a bit in its middle
                n.card.files[name] = bytes(data)
            if change:
                change(n, when)
        self.c, self.ex, self.at, self.pictures, self.shots = collections.Counter(), {}, None, pictures, 0
        run = ck.Run(nex, pack, z80, change2, machine=Player)
        self.md5, self.n, self.sites = run.md5, run.n, run.sites
        self.o = Player(ck.rom())
        self.book = Book(folder)
        z = z80tonex.Z80Snapshot(z80)
        for b, d in z.banks.items():
            self.o.pages[2 * b], self.o.pages[2 * b + 1] = bytearray(d[:PAGE]), bytearray(d[PAGE:])
        self.painter = ck.Painter(folder, {b: bytes(d) for b, d in z.banks.items()})
        R = [z.a, z.f, z.bc >> 8, z.bc & 255, z.de >> 8, z.de & 255, z.hl >> 8, z.hl & 255, z.ix >> 8, z.ix & 255, z.iy >> 8, z.iy & 255, z.sp, 0, z.i, z.r,
             z.a_, z.f_, z.bc_ >> 8, z.bc_ & 255, z.de_ >> 8, z.de_ & 255, z.hl_ >> 8, z.hl_ & 255, z.pc, 0, z.iff1, z.im, 0]
        for m in (self.o, self.n):
            r = m.sim.registers
            m.real, m.t_last = 0.0, 0
            r[:] = R
            m.nr[7] = 0
            for s, p in enumerate(m.home(z.port7ffd)):
                m.put(s, p)
            m.c.clear()
            if idle is not None:
                m.idle = idle
        self.n.dark = self.at_dark
        self.unlit, self.got, self.base, self.what, self.table = [], None, None, None, []
        self.music, self.six, self.later = set(), None, {}
        lo = rl.STV - 0x8000                                    # not-address: where bank 2 stands
        self.sites = {(p, i) for p in range(16) for i in range(PAGE) if self.o.pages[p][i] != self.n.pages[p][i] and not (p == 4 and lo <= i < lo + rl.NSTATE)}
        self.c['bytes of the game the build changes'] = len(self.sites)
        self.o.cells = {0x4000 | r >> 3 << 11 | (r & 7) << 5 | c: 1 for r in range(9, 24) for c in range(32)}         # not-address: the game file has its title's text on show, rows 9 to 23
        self.cut = None

    def fail(self, k, *info):
        self.c[k + '!'] += 1
        self.ex.setdefault(k, [])
        if len(self.ex[k]) < 4:
            self.ex[k].append((self.at,) + info)

    def at_dark(self, n):
        n.flush()
        self.unlit.append(n.picture(n.screen()))

    def same(self, name):
        """Memory and registers of both, after the same way through the game's code"""
        o, n = self.o, self.n
        for m in (o, n):
            m.flush()
        six = o.pages[12] + o.pages[13]                         # not-address: bank 6: what the original changes there is its player's
        if self.six:
            self.music |= {(12 + (i >> 13), i & 0x1FFF) for i in np.flatnonzero(np.frombuffer(bytes(six), np.uint8) != np.frombuffer(self.six, np.uint8)).tolist()}
        self.six = bytes(six)
        d = [k for k in ck.hooklib.CMP_R if k != 15 and o.R[k] != n.R[k]]        # not-address: R counts instructions
        if name == 'step' and o.R[SP] - n.R[SP] in (0, 2):      # inside the dissolve, which the build calls once more; its next instruction is EI
            d = [k for k in d if k not in (SP, IFF)]
            if self.whole_page():                               # the last byte the game's dissolve took from its screen, which is all lit then
                d = [k for k in d if k not in (16, 17)]         # not-address: A', F'
        # the game's own drawing of the girls leaves its last numbers behind in the registers. The build does not run it: such a register may
        # differ until the game writes it again, that is as long as both still hold the same two numbers
        new = {k: (o.R[k], n.R[k]) for k in d}
        drew, self.drew = o.plots != self.drew, o.plots
        left = [k for k in d if k not in (SP, IFF, IVEC, 27) and (drew or self.left.get(k) == new[k])]          # not-address: the interrupt mode
        self.left = {k: new[k] for k in left}
        self.c['stops with registers as the game\'s own drawing leaves them'] += bool(left)
        d = [k for k in d if k not in left]
        behind = (n.sung - n.steps) - (o.sung - o.steps)
        if abs(behind - self.behind) > 1:
            self.fail('the music lost frames', behind - self.behind)
        self.behind = behind
        if d:
            self.fail('registers differ', d, [hex(o.R[k]) for k in d], [hex(n.R[k]) for k in d])
        if o.slots != n.slots or o.o7 != n.o7:
            self.fail('memory slots differ', n.slots, o.slots)
        if n.nr[7] & 3:
            self.fail('speed not given back', n.nr[7])
        lo, sp = rl.STV - 0x8000, o.R[SP] - 0x8000              # not-address: where bank 2 stands
        for p in range(16):
            if o.pages[p] == n.pages[p]:
                continue
            a, b = np.frombuffer(bytes(o.pages[p]), np.uint8), np.frombuffer(bytes(n.pages[p]), np.uint8)
            for i in np.flatnonzero(a != b):
                i = int(i)
                if p in (12, 13):                               # not-address: bank 6: looked at in the end; "Atari ST music" changes two places there
                    if (p, i) not in self.sites:
                        self.later.setdefault((p, i), self.at)
                    continue
                if p == 5 and i in SEED:                        # the game makes its random numbers from R, which counts instructions
                    continue
                if (p, i) in self.sites or p == 4 and (lo <= i < lo + rl.NSTATE or 0 <= sp - i <= ck.under(n)) or ck.by_music(n, p, i, a[i], b[i]):
                    continue
                if rl.in_plots(p, i) or p == 10 and self.whole_page() and name == 'step' and i < 0x1B00:       # not-address: the screen on show: the mask of a whole page
                    continue
                if p in (10, 14) and i < 0x1800 and self.figure_dot(i, a[i] ^ b[i]):                     # not-address: the pixels
                    continue
                self.fail('memory differs', p, hex(i), int(a[i]), int(b[i]))
                break
        for b in n.bad:
            self.fail('not allowed: ' + b)
        n.bad = []
        if n.card.bad:
            self.fail('card', n.card.bad[:2])
            n.card.bad.clear()

    def whole_page(self):
        return self.region and self.region[0] == 0 and not self.playing

    def girls(self):
        """[(x, y, painting)] of what the game's plotters drew since the page was cleared"""
        out = []
        for k, y, x, pic in self.o.drawn:
            name = ('P%d' if k == 'P' else 'S%d') % pic
            if name not in self.painter.p.fig:
                self.fail('a figure no painting is known for', name)
                continue
            out.append((2 * x - 1, y - 33, self.painter.p.fig[name]))                  # not-address: a painted figure has a dot of margin; the game counts from line 32
        return out

    def figure_dot(self, i, bits):
        y, x = (i >> 5 & 0xC0) | (i >> 2 & 0x38) | i >> 8 & 7, (i & 31) * 8              # not-address: a screen address
        if any(2 * tx - 1 <= x + 7 and x <= 2 * tx + 16 and ty - 32 <= y < ty - 16 for tx, ty in self.o.trail):         # not-address: a small picture
            return True
        for fx, fy, f in self.girls():
            h, w = f.shape
            if fy - 2 <= y < fy + h + 2 and fx - 8 <= x < fx + w + 8:
                return True
        return False

    def page(self, name):
        """What the original shows now -> the painting under it"""
        o = self.o
        s = o.screen()
        if name == 'title':
            return 'title', self.book.title
        if name in ('controls', 'key') and not self.after_over:
            return 'controls', self.book.controls()
        bits = rl.screen_bits(s)
        on, _ = letters(s, o.cells, False)
        for x, y, f in self.girls():
            h, w = f.shape
            on[max(0, y - 2):y + h + 2, max(0, x - 8):x + w + 8] = True
        for tx, ty in o.trail:
            on[max(0, ty - 34):ty - 14, max(0, 2 * tx - 8):2 * tx + 24] = True            # not-address: a small picture and its neighbours
        rest = bits & ~on
        rest[ck.LINES:] = False
        if name == 'credits' or self.credits:
            return 'page', self.book.back
        if rest.sum() > 300:                                    # not-address: dots
            return self.book.picture(s)
        return 'page', self.book.back

    def expect(self, name):
        """-> 192 x 256 colours a player should see, from the original's screen"""
        o = self.o
        s = o.screen()
        if self.what in self.own:                               # the game's own page, only its girls are the painted ones
            want = coloured(s)
            for tx, ty in o.trail:
                want[max(0, ty - 32):max(0, ty - 16), 2 * tx:2 * tx + 16] = 0            # not-address: a small picture's place
            for x, y, f in self.girls():
                h, w = f.shape
                x0, y0, x1, y1 = max(0, x), max(0, y), min(256, x + w), min(192, y + h)
                if x0 >= x1 or y0 >= y1:
                    continue
                t = f[y0 - y:y1 - y, x0 - x:x1 - x]
                want[y0:y1, x0:x1] = np.where(t >= 0, t, 0)
            return want
        want = self.base[1].copy()
        on, ink = letters(s, o.cells, self.credits)
        for x, y, f in self.girls():
            h, w = f.shape
            x0, y0, x1, y1 = max(0, x), max(0, y), min(256, x + w), min(192, y + h)
            if x0 >= x1 or y0 >= y1:
                continue
            t = f[y0 - y:y1 - y, x0 - x:x1 - x]
            q = want[y0:y1, x0:x1]
            q[t >= 0] = t[t >= 0]
        want = np.where(on, ink, want)
        return want

    def bar(self, want):
        want[ck.LINES:] = self.panel()
        return want

    def panel(self):
        o = self.o
        m = o.pages[4] + o.pages[5]
        at = S('local.data.digits') - 0x8000                    # not-address: where bank 2 stands
        self.painter.digits = [bytes(m[at + 8 * i:at + 8 * i + 8]) for i in range(10)]
        return self.painter.panel(o.pages[10])

    def compare(self, want, what, exact=False):
        n = self.n
        got = n.picture(n.screen())
        self.got = got
        far = np.max([abs((want >> k & 7) - (got >> k & 7)) for k in (0, 3, 6)], 0)
        bad = far > (0 if exact else 1)
        self.c['pictures compared'] += 1
        self.c['... dots that are the neighbouring shade'] += int((far == 1).sum())
        if bad.any():
            ys, xs = np.nonzero(bad)
            y, x = int(ys[0]), int(xs[0])
            self.fail(what, self.what, int(bad.sum()), 'x %d-%d y %d-%d' % (xs.min(), xs.max(), ys.min(), ys.max()), 'at %d,%d wants %03o shows %03o' % (x, y, want[y, x], got[y, x]))
        return not bad.any()

    def shot(self, name, want=None):
        if not self.pictures:
            return
        os.makedirs(self.pictures, exist_ok=True)
        a = self.got if want is None else np.hstack([self.got, want])
        ck.png(a, '%s/%03d_%s.png' % (self.pictures, self.shots, name))
        self.shots += 1

    # ---- one stop after the other ----
    after_over = credits = False
    region, behind, playing, drew, left = None, 0, False, 0, {}

    def mask(self, steps):
        """Which dots of the region the original's dissolve has left after so many steps: it takes them with the bytes of the ROM"""
        start, lines = self.region
        a = np.ones((192, 256), bool)
        rom = np.frombuffer(self.rom48, np.uint8)
        for s in range(steps):
            at = 120 + 256 * s                                  # not-address: where the game's dissolve reads its first step
            a[start:start + lines] &= np.unpackbits(rom[at:at + 32 * lines]).reshape(lines, 256) > 0
        return a

    def look(self, name):
        """The build's picture at this stop"""
        o, n = self.o, self.n
        if name == 'pass':
            self.scenery()
        if name in ('load', 'loaded', 'pass'):
            self.base, self.credits, self.after_over = None, False, False
            return
        if name == 'fade':
            m = o.pages[4] + o.pages[5]
            at = S('local.dissolve.draw') + 1 - 0x8000          # not-address: where bank 2 stands
            a = m[at] | m[at + 1] << 8
            self.region = (a >> 5 & 0xC0 | a >> 2 & 0x38, m[at + 6])                # not-address: a screen address: its line; how many lines
            self.k = 0
            if self.playing:
                return
            self.full, self.bits = None, rl.screen_bits(o.screen())
            return
        if self.region and name in ('step', 'gone'):
            if name == 'step':
                self.k += 1
            if self.playing:
                if name == 'gone':
                    self.region, o.cells, o.drawn, o.trail, self.playing = None, {}, [], set(), False
                    self.last_bar = self.panel() if self.has_panel() else None
                return
            return self.dissolve(name)
        if name == 'credits':
            self.credits = True
        if name in ('over', 'over key'):
            self.after_over = True
        if name in ('title', 'controls') or self.base is None or name != self.was and name != 'curtain':
            self.base = self.page(name)
            self.what = self.base[0]
        self.was = name
        want = self.expect(name)
        if self.has_panel():
            want = self.bar(want)
        if name in ('flash', 'flash white'):
            want[:ck.LINES] = coloured(o.screen())[:ck.LINES]
        if name == 'curtain' and self.what not in self.own:
            at = np.frombuffer(o.screen()[0x1800:0x1B00], np.uint8).reshape(24, 32)                                                # not-address: the colours
            shut = np.repeat((at[:9] == 0).all(0), 8)           # not-address: every curtain is nine rows or higher
            q = self.base[1].copy()
            q[:, shut] = 0
            on, ink = letters(o.screen(), o.cells, self.credits)
            want = np.where(on, ink, q)
            self.c['steps of the curtain'] += 1
            if shut.all():
                self.base = 'dark', np.zeros((192, 256), np.int32)
        if name == 'extra' and self.has_panel():                # the game lights a letter of its panel just before the frame, the build paints the panel just behind it
            late, self.last_bar = self.last_bar, want[ck.LINES:].copy()
            got = n.picture(n.screen())[ck.LINES:]
            if late is not None and (got != self.last_bar).any() and (got == late).all():
                want[ck.LINES:] = late
                self.c['frames in which the panel comes one frame late'] += 1
        self.compare(want, 'the picture differs: ' + name)
        self.c['stops: ' + name] += 1
        if name in ('wait', 'title', 'controls', 'key', 'clear wait', 'extra wait', 'over', 'credits', 'end') or name in ('letter', 'curtain', 'flash', 'flash white', 'clear', 'extra') and self.c['stops: ' + name] % 40 == 9:
            self.shot(name.replace(' ', '_') + '_' + self.what)

    was = last_bar = None

    def scenery(self):
        """A page before it must leave no trace in a scene: the places' painting where no sprite stands"""
        n, m = self.n, self.o.pages[4] + self.o.pages[5]
        scene = m[S('local.data.scene.number') - 0x8000]        # not-address: where bank 2 stands
        at = S('local.data.cells') - 0x8000                     # not-address: where bank 2 stands
        got = n.picture(n.screen())
        if scene in rp.BOSSES or not n.sprites_on.any():
            return
        want = self.painter.ground(scene, bytes(m[at:at + 176]))                         # not-address: the cells of a scene
        bad = (got[:ck.LINES] != want) & ~n.sprites_on[:ck.LINES]
        self.c['scenes looked at behind a page'] += 1
        if bad.sum() > 0:
            ys, xs = np.nonzero(bad)
            self.fail('the scenery differs behind a page', scene, int(bad.sum()), 'x %d-%d y %d-%d' % (xs.min(), xs.max(), ys.min(), ys.max()))

    def has_panel(self):
        o = self.o
        s = o.screen()
        on, _ = letters(s, o.cells, False)
        return int((rl.screen_bits(s) & ~on)[ck.LINES:].sum()) > 200                    # not-address: dots of the game's panel

    def dissolve(self, name):
        o = self.o
        start, lines = self.region
        want = self.expect(name)
        if self.k == 1 and name == 'step':
            self.whole = want
            self.with_bar = self.has_panel()
        m = self.mask(17 if name == 'gone' else self.k - 1)     # not-address: the steps of a dissolve
        now = rl.screen_bits(o.screen())
        if name == 'step' and (now != self.bits & m).any():
            self.fail('the original\'s dissolve is not what this check takes it for', self.k)
        if start == 0 and self.what not in self.own:            # the whole page goes
            for l in range(start + lines, 192):
                m[l] = m[l - 8]
            want = np.where(m, self.whole, 0)
        if self.with_bar:
            want = self.bar(want)
        self.c['steps of dissolves'] += 1
        if name == 'gone':
            self.region = None
            if start == 0:
                self.c['dots the original leaves after a dissolve'] += int(now[start:start + lines].sum())
                want = np.zeros((192, 256), np.int32)
                want = self.bar(want) if self.with_bar else want
                self.base = None
            else:
                want = self.base[1].copy() if self.what not in self.own else coloured(o.screen())
                want = self.bar(want) if self.with_bar else want
            o.cells, o.drawn, o.trail = {}, [], set()
            self.credits = False
        self.compare(want, 'the dissolve differs' if name == 'step' else 'something stays after the dissolve')
        if self.k == 8 and name == 'step':                      # not-address: a step in the middle
            self.shot('dissolve_' + str(self.what))

    def run(self, part, stops=100000):
        """part: [(stop, what to do there)], the last one ends it"""
        todo = list(part)
        o, n = self.o, self.n
        t = 0, 0
        self.rom48 = ck.rom()
        while todo and stops:
            stops -= 1
            self.unlit = []
            before, lost = self.got, o.lost
            a, b = o.go(), n.go()
            o.hard_rom()
            n.hard_rom()
            if n.into_rom:
                self.fail('the build writes into the ROM')
                n.into_rom = 0
            self.at = a, o.frames
            self.c['stops'] += 1
            if a != b:
                self.fail('the two go different ways', a, b, hex(o.R[PC]), hex(n.R[PC]))
                break
            if a == 'fade':
                self.playing = self.base is None                # a scene dissolves: the scenes' check looks at it
            if a in ('load', 'loaded', 'pass') or self.playing:
                o.flush()
                n.flush()
                self.behind = (n.sung - n.steps) - (o.sung - o.steps)                # in play the music goes with the passes
                self.look(a)
                self.drew = -1                                  # what play leaves in the registers
                if a in ('loaded', 'pass'):                       # the pages before took the build some frames longer: R, and the random number made from it, start equal
                    n.R[15] = o.R[15]                           # not-address: R
                    for i in SEED:
                        n.pages[5][i] = n.m[0xA000 + i] = o.pages[5][i]                  # not-address: where page 5 stands
            else:
                self.same(a)
                self.look(a)
                if o.lost == lost:                              # the game itself works with interrupts off in some dissolves
                    self.waiting(before)
            f = o.frames - t[0], n.frames - t[1]
            t = o.frames, n.frames
            if f[0] != f[1] and a not in ('load', 'loaded', 'pass') and not self.playing:
                self.table.append((a, self.what) + f + (len(self.unlit),))
            if a != todo[0][0] and a in KEYED:
                o.press('5')
                n.press('5')
            if a == todo[0][0]:
                _, do = todo.pop(0)
                for what, *x in do:
                    for m in (o, n):
                        if what == 'key':
                            m.press(*x)
                        elif what == 'poke':
                            for i, v in enumerate(x[1]):
                                m.pages[4 + (x[0] + i >> 13 & 1)][x[0] + i & 0x1FFF] = v                # not-address: bank 2, a page's bytes
                                m.m[x[0] + i] = v
                        elif what == 'pc':
                            m.R[PC] = x[0]
        lo, hi = min(self.music, default=(0, 0)), max(self.music, default=(0, 0))        # the player's own variables: what it changed in the original, from the first to the last
        self.c['the player\'s variables, bytes'] = hi[1] - lo[1] + 1 if hi[0] == lo[0] else PAGE
        for k in sorted(k for k in self.later if not lo <= k <= hi):
            self.at = self.later[k]
            self.fail('memory of the player\'s bank differs', k)
        self.c['times the original wrote into the ROM'] = o.into_rom
        return self.c

    def waiting(self, before):
        """The frames in which the card was read: nothing half done may have been on show"""
        for q in self.unlit:
            self.c['frames with interrupts off'] += 1
            ok = not q[:ck.LINES].any() or any(g is not None and (g[:ck.LINES] == q[:ck.LINES]).all() for g in (before, self.got))
            if not ok:
                self.c['... with another picture than before and after'] += 1
                if len(self.ex.setdefault('another picture', [])) < 4:
                    self.ex['another picture'].append(self.at)


def report(d, name):
    out = ck.report(d, name)
    if d.book.used:
        out += '\n  pictures by their references, dots that differ: ' + ', '.join('%s %d' % q for q in sorted(d.book.used.items()))
    return out + ''.join('\n  %s %s: %d frames, painted %d, of them %d with interrupts off' % t for t in d.table)


T = 'title'
KEYED = ('clear wait', 'over key', 'credits', 'end')            # these pages stay until a key is pressed
PARTS = {
    'attract': [(T, ()), ('wait', ()), ('wait', ()), ('wait', ()), ('wait', ()), (T, ()), (T, ())],
    'controls': [(T, [('key', '3')]), ('controls', [('key', '3', 9)]), ('controls', [('key', '4', 9)]), ('key', [('key', 'E')]), ('key', [('key', 'D')]), ('key', [('key', 'R')]),
                 ('key', [('key', 'T')]), ('key', [('key', 'G')]), ('key', [('key', 'H')]), ('controls', [('key', '8', 9)]), ('key', [('key', 'K')]), ('key', [('key', 'J')]), ('key', [('key', 'I')]),
                 ('key', [('key', 'U')]), ('key', [('key', 'O')]), ('key', [('key', 'B')]), ('controls', [('key', 'X', 9)]), (T, ())],
}
ONE, TWO = (T, [('key', '1')]), (T, [('key', '2')])
FIRST = ('pass', ())                                            # a scene's first pass: from the second on the game is where a player may be


def scenes(start, *n):
    """One scene number after the other, each as the game goes to it when a scene is done"""
    out = [start]
    for k in n:
        out += [FIRST, ('pass', [('poke', S('local.data.scene.number'), [k]), ('pc', AT('scene'))])]
    return out


STORIED = (2, 10, 34)
PARTS['start'] = [ONE, FIRST, FIRST]
PARTS['start of two'] = [TWO, FIRST, FIRST]
PARTS['all scenes 1'] = scenes(ONE, *range(1, 12)) + [FIRST]
PARTS['all scenes 2'] = scenes(ONE, *range(12, 24)) + [FIRST]
PARTS['all scenes 3'] = scenes(ONE, *range(24, 35)) + [FIRST]
AT_PASS = lambda *do: ('pass', [('poke', S('local.data.' + a), b) for a, b in do])               # noqa: E731
LETTERS1, LETTERS2, ON, SCORES = 'page.letters1', 'page.letters2', 'player1.on', 'page.score1'
PARTS['attract / ear'] = [(T, ()), ('wait', ()), (T, ())]      # the game's waits take the high tape input for a key, as on the first Spectrums
PARTS['extra'] = [ONE, FIRST, AT_PASS((LETTERS1, [31])), ('load', ())]
PARTS['extra of the second'] = [TWO, FIRST, AT_PASS((LETTERS2, [31])), ('load', ())]
PARTS['both clear'] = scenes(TWO, 3, 4) + [('load', ())]
PARTS['over'] = [ONE, FIRST, AT_PASS((ON, [0, 0]), (SCORES, [0] * 6)), (T, ())]
PARTS['names'] = [TWO, FIRST, AT_PASS((ON, [0, 0]), (SCORES, [5, 0, 0, 4, 0, 0])), ('key', [('key', 'J')]), ('key', [('key', 'O')]), ('key', [('key', '\n')]), ('key', [('key', 'N')]),
                  ('key', [('key', '\n')]), (T, ())]
PARTS['end'] = scenes(ONE, 35) + [('end', [('key', '5')]), ('load', ())]


# ---- broken builds: name -> (the part it is looked for in, what is broken in the pages of the started build) ----
HOOKS, CODE = ck.HOOKS, ck.CODE


def _row(p, call, k, new):
    """Byte k (0 picture, 1 line, 2 flags) of the row of the pages' table that belongs to one of the game's calls"""
    a = p[HOOKS].index((S('local.page.' + call) + 3).to_bytes(2, 'little')) + 2 + k
    if p[HOOKS][a] == new:
        raise ValueError('the fault changes nothing')
    p[HOOKS][a] = new


def _find(page, old, new, after=b''):
    """The first place of the pattern old (a dot is any byte) behind the bytes after becomes new"""
    import re
    at = page.index(after)
    m = re.compile(old, re.S).search(bytes(page), at)
    page[m.start(1):m.end(1)] = new


ROUTINE = {'page': b'\xE5\xF5\xC5\xD5\xE5\xDD\xE5\x08', 'both': b'\x3A\xAA\x8C\xB7', 'curtain': b'\xED\x44\xC6\x11'}                # how the hooks begin
FAULTS = {
    'BOSS CLEAR!: the text is not drawn': ('both clear', lambda p: _row(p, 'clear.text', 1, 175)),
    'EXTRA: the text is not drawn': ('extra', lambda p: _row(p, 'extra.text', 1, 175)),
    'GAME OVER: the text is not drawn': ('over', lambda p: _row(p, 'over', 1, 175)),
    'the second name\'s page: the text is not drawn': ('names', lambda p: _row(p, 'name2', 1, 191)),
    'the title without its first line of text': ('controls', lambda p: _row(p, 'title.text', 1, 104)),
    'another story\'s picture': ('start', lambda p: _row(p, 'story', 0, 17)),
    'the title is not darkened under the controls': ('controls', lambda p: _row(p, 'controls', 0, 0)),
    'the screen\'s colours are not kept over a dissolve': ('start', lambda p: _find(p[CODE], rb'\x21\x00\x58\x11\x00\x78\x01\x00\x03(\xED\xB0)', b'\0\0')),
    'one shade of the gold letters': ('start', lambda p: _find(p[CODE], rb'\xFE(\xF8)\xF0\xC8', b'\xE0')),
    'the shades do not change from line to line': ('start', lambda p: _find(p[CODE], rb'\xED\x91\x62(\xC0)', b'\0')),
    'the letters are gone at the first step of a dissolve': ('start', lambda p: _find(p[CODE], rb'\xCB\x20\x30\x02\x79(\x12)\x1C', b'\0')),
    'the lines below the game\'s dissolve stay': ('start', lambda p: _find(p[HOOKS], rb'\x3A\x0A\x00(\xB7)\xC4', b'\xAF')),
    'the curtain one column late': ('start', lambda p: _find(p[HOOKS], rb'\xED\x44\xC6(\x11)', b'\x10')),
    'the flash is not seen': ('both clear', lambda p: _find(p[HOOKS], rb'\x43\x20\xED\x91\x1C\x04\xED\x91\x1A\x00\xED\x91\x1A(\xFF)', b'\0')),
    'the girls behind the paper of the game\'s own page': ('attract / damaged', lambda p: _find(p[CODE], rb'\x28\x04\xED\x91\x15(\x09)', b'\x11')),
    'the panel does not count at BOSS CLEAR!': ('both clear', lambda p: _find(p[HOOKS], rb'\xCD\x53\x9F.*?\xED\x91\x50\x57(\xCD)', b'\x3A')),
    'the music stands while the card is read': ('attract', lambda p: _find(p[CODE], rb'\x3A..(\xB7)\xC8\x2A', b'\xAF')),
    'HL and DE exchanged behind a page': ('attract', lambda p: _find(p[HOOKS], rb'\xDD\xE1(\xE1\xD1)\xC1\xF1\xC9', b'\xD1\xE1')),
    'interrupts stay off behind a page': ('attract', lambda p: _find(p[HOOKS], rb'\xE2..(\xFB)\x08\xF1\x08', b'\0')),
    'the speed is not given back behind a page': ('attract', lambda p: _find(p[HOOKS], rb'\xED\x92(\x07)\xF1\xF1\xE2..\xFB\x08\xF1\x08', b'\x08')),
    'no girls on the page of scores': ('attract', lambda p: _find(p[HOOKS], rb'\xE6\x03\xFE(\x03)\x20', b'\x04')),
    'the rising letter is missing': ('extra', lambda p: _find(p[HOOKS], rb'\x18.\xDD\xE1(\xCD)', b'\x3A')),
    'one girl of two at BOSS CLEAR!': ('both clear', lambda p: _find(p[HOOKS], rb'\x3A\xAB\x8C(\xB7)', b'\xAF')),
    'the page has the scenes\' colours': ('start', lambda p: _find(p[CODE], rb'\x3E(\x4D)\xCD', b'\x2A')),
    'the scene keeps the page\'s colours': ('start', lambda p: _find(p[CODE], rb'\x3A\x0C\x00(\xB7)\xC4', b'\xAF')),
    'a damaged picture is shown all the same': ('attract / damaged', lambda p: _find(p[86], rb'(\x32\x0D\x00)', b'\0\0\0')),
}


class Found(Exception):
    pass


def open_part(argv, name, **more):
    part, _, how = name.partition(' / ')
    d = Duo(argv[1], argv[2], argv[3], rp.folder(), damaged=tuple(ENTRIES) if how == 'damaged' else (), idle=0xFF if how == 'ear' else None, **more)      # not-address: port 0xFE's bits
    return d, PARTS.get(name) or PARTS[part]


def fault(argv, name):
    part, breaks = FAULTS[name]

    def change(n, when):
        if when == 'started':
            before = {k: bytes(v) for k, v in n.pages.items()}
            breaks(n.pages)
            if all(bytes(v) == before.get(k) for k, v in n.pages.items()):
                raise ValueError('the fault changed nothing: ' + name)
    d, todo = open_part(argv, part, change=change)
    fail = d.fail

    def found(k, *info):
        fail(k, *info)
        raise Found
    d.fail = found
    try:
        d.run(todo)
    except Found:
        pass
    except RuntimeError as e:
        return str(e)[:60], d.at
    return '; '.join(k for k in d.c if k.endswith('!')), d.at


def main(argv):
    if argv[0] == 'run':
        d, todo = open_part(argv, argv[4], pictures=argv[5] if len(argv) > 5 else None)
        d.run(todo)
        print(report(d, 'pages: ' + argv[4]))
        return any(k.endswith('!') for k in d.c)
    if argv[0] == 'faults':
        ran = missed = 0
        for f in argv[1:4]:
            with open(f, 'rb') as h:
                print('  file %s  MD5 %s' % (os.path.basename(f), hashlib.md5(h.read()).hexdigest()))
        for name in FAULTS:
            if len(argv) > 4 and not any(a in name for a in argv[4:]):
                continue
            seen, at = fault(argv, name)
            ran, missed = ran + 1, missed + (not seen)
            print('%s  %-55s at %s: %s' % ('found ' if seen else 'MISSED', name, at, seen), flush=True)
        print('%d faults planted, %d missed' % (ran, missed))
        return missed
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
