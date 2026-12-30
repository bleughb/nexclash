"""Bomb Jack with "Painted scenery", checked: the painted game beside the original, a frame at a time on a recording's IN values, with the picture
pack read through the card's calls. At every frame's end
- registers and memory are the original's (what bomb_jack.lockstep asks of the clash fix, asked of this build);
- the picture the Next shows (Layer 2, its palette, its priority colours, the sprites, the game's own screen where Layer 2 is see-through) is the
  one the paintings make of the original's state: Look, which draws from the files of the paintings and the original's own steps alone and
  knows no slot, pattern, palette number or page of the build.

    python -m nexclash.bomb_jack_painted_check RECORDING.rzx [STOP]          with $NEXCLASH_PAINTINGS
    python -m nexclash.bomb_jack_painted_scenes FOLDER-OF-RECORDINGS         scenes no recording has, and the broken builds: every one must be seen
"""
import collections
import json
import os
import sys

import numpy as np

from . import bomb_jack as bj
from . import bomb_jack_music as mu
from . import bomb_jack_music_check as mc
from . import bomb_jack_painted as pp
from . import esxsim

PATH = 'C:/GAMES/BOMBJACK.NXB'
W, H = 208, 192
OWN = 9                                             # no colour: the game's own screen shows there
LOWER = 4                                           # the stack in a routine of the game that a hook calls: the way back into the hook and the speed the hook found
SHOWS = {0x12, 0x14, 0x15, 0x16, 0x17, 0x18, 0x1C, 0x43, 0x68, 0x69, 0x70, 0x71}      # NextRegs that change what is seen at once


# ---- the Next -------------------------------------------------------------------------------------------------------------------

class Next:
    """Pages, palettes, Layer 2, sprites and the card as the build's code sees them"""

    def __init__(self, sim, patch, files):
        self.sim, self.m, self.R = sim, sim.memory, sim.registers
        self.alt = bytes(patch.altrom_low[1]) + bytes(patch.page)
        self.pages = {}
        for b, data in patch.extra_banks.items():
            self.pages[2 * b], self.pages[2 * b + 1] = bytearray(data[:8192]), bytearray(data[8192:16384])
        self.home = [255, 255, 10, 11, 4, 5, 0, 1]
        self.map = list(self.home)
        self.nr = {7: 0, 0x50: 255, 0x51: 255, 0x8C: 0xC0, 0x0A: 0, 0x12: 8, 0x14: 0xE3, 0x15: 0}
        for k in range(8):
            self.nr[0x50 + k] = self.map[k]
        self.pal = {k: [(c, int(c & 3 != 0)) for c in range(256)] for k in range(8)}      # as the machine starts: no colour is black by chance
        self.palx = 0
        self.half = None
        self.l2on = False
        self.l2clip = []
        self.pattern = bytearray(16384)
        self.pidx = 0
        self.attr = [[0] * 5 for _ in range(128)]
        self.spr = 0
        self.card = esxsim.Card(files)
        self.bad = []
        self.sel, self.twin, self.mode, self.guard = 0, None, 0xC0, None      # mode: NR 0x8C outside the build's code: the start-up is called while the ROM is copied
        self.music, self.keys, self.reg, self.ay = getattr(patch, 'ways', None), lambda port: 0xBF, 0, []        # what goes to the AY: (register, value)
        self.fixed = False
        self.t = [0, 0, 0, 0]                        # the build's own code: T at each speed
        self.m[:0x4000] = self.alt
        from . import z80n
        sim.low_writes = True
        z80n.install(sim, self.nextreg)

    def slot(self, k, v):
        m, a = self.m, k * 8192
        was = self.map[k]
        if was == v:
            return
        now = bytes(m[a:a + 8192])
        if was == 255:
            self.copied(k)
        else:
            self.pages[was] = bytearray(now)
        if v == 255:
            m[a:a + 8192] = self.alt[a:a + 8192]
        else:
            m[a:a + 8192] = bytes(m[self.map.index(v) * 8192:][:8192]) if v in self.map else self.pages.setdefault(v, bytearray(b'\xA5' * 8192))
        self.map[k] = v
        twin = [j for j in range(8) if self.map.count(self.map[j]) > 1 and self.map[j] != 255]
        self.twin = twin and (twin, bytes(m[twin[0] * 8192:][:8192]))

    def copied(self, k):
        """The ROM's copy at slot k: written only with NR 0x8C's bit 6, once the game runs"""
        a = k * 8192
        now = bytes(self.m[a:a + 8192])
        if now != self.alt[a:a + 8192]:
            if self.mode == 0x80 and self.nr[0x8C] == 0xC0:
                self.alt = self.alt[:a] + now + self.alt[a + 8192:]
            else:
                self.bad.append('a write into the ROM')

    def nextreg(self, r, v):
        if r == 0x8C:
            for k in (0, 1):
                if self.map[k] == 255:
                    self.copied(k)
        self.nr[r] = v
        if r == 7 and self.map[0] == 255 and not v:
            self.fixed = True                        # the hooks of the build without the painting go back to 3.5 MHz whatever they found
        if 0x50 <= r <= 0x57:
            self.slot(r - 0x50, v)
        elif r == 0x34:
            self.spr = v & 127
        elif 0x35 <= r <= 0x39:
            self.attr[self.spr][r - 0x35] = v
        elif r == 0x40:
            self.palx, self.half = v, None
        elif r == 0x43:
            self.half = None
        elif r == 0x44:
            if self.half is None:
                self.half = v
            else:
                self.pal[self.nr.get(0x43, 0) >> 4 & 7][self.palx] = (self.half, v)
                self.palx, self.half = self.palx + 1 & 255, None
        elif r == 0x41:
            self.pal[self.nr.get(0x43, 0) >> 4 & 7][self.palx] = (v, int(v & 3 != 0))
            self.palx = self.palx + 1 & 255
        elif r == 0x1C and v & 1:
            self.l2clip = []
        elif r == 0x18:
            self.l2clip.append(v)
        if self.guard and r in SHOWS:
            self.guard('NextReg %02X' % r)

    def out(self, port, v):
        if port == 0x123B:
            self.l2on = bool(v & 2)
            if v & 5:
                self.bad.append('Layer 2 mapped over memory')
            if self.guard:
                self.guard('Layer 2 %s' % ('on' if v & 2 else 'off'))
        elif port == 0x303B:
            self.pidx = (v & 63) << 8 | (v & 128)
        elif port & 255 == 0x5B:
            self.pattern[self.pidx] = v
            self.pidx = self.pidx + 1 & 0x3FFF
        elif port == 0x243B:
            self.sel = v
        elif port == 0x253B:
            self.nextreg(self.sel, v)
        elif self.music and port & 0xC002 == 0xC000:
            self.reg = v
        elif self.music and port & 0xC002 == 0x8000:
            self.ay.append((self.reg, v))
        else:
            self.bad.append('OUT to %04X' % port)

    def inp(self, port):
        if port == 0x243B:
            return self.sel
        if port == 0x253B:
            return self.map[self.sel - 0x50] if 0x50 <= self.sel <= 0x57 else self.nr.get(self.sel, 0)
        if self.music and not port & 1:
            return self.keys(port)
        self.bad.append('IN from %04X' % port)
        return 255

    def ours(self, lo, hi):
        """The build's own code runs, not the game's"""
        pc = self.R[24]
        return ((lo <= pc < hi or self.music and self.music['rom'] <= pc < self.music['rom_end']) and self.map[1] == 255 or self.map[0] != 255 or self.map[1] != 255
                or self.map[7] != 1 or self.nr[0x8C] != self.mode)

    def step(self):
        R, m = self.R, self.m
        t, s, self.last = R[25], self.nr[7] & 3, R[24]
        if R[24] == 8 and self.nr.get(0x0A, 0) & 0x10:
            self.card.rst8(R, m, self.nr)
        else:
            self.sim.opcodes[m[R[24]]]()
        self.t[s] += R[25] - t
        if self.twin:                                # one page in two slots is one memory
            for j in self.twin[0]:
                b = bytes(m[j * 8192:(j + 1) * 8192])
                if b != self.twin[1]:
                    for i in self.twin[0]:
                        m[i * 8192:(i + 1) * 8192] = b
                    self.twin = self.twin[0], b
                    break

    def picture(self, sprites=True):
        """What the 256 x 192 dots show -> (their colours, r, g, b of 0 to 7, how many come from the game's own screen)"""
        first = 2 * self.nr[0x12]
        num = np.frombuffer(b''.join(bytes(self.m[self.map.index(p) * 8192:][:8192]) if p in self.map else bytes(self.pages.get(p, bytes(8192)))
                                     for p in range(first, first + 6)), np.uint8).reshape(192, 256)
        pal = np.array([(a >> 5, a >> 2 & 7, (a & 3) << 1 | b & 1, b >> 7, a == self.nr[0x14]) for a, b in self.pal[5 if self.nr.get(0x43, 0) & 4 else 1]], np.uint8)
        dot = pal[num]
        see = dot[:, :, 4] > 0
        if not self.l2on or self.l2clip != [0, 255, 0, 191] or self.nr.get(0x16) or self.nr.get(0x17) or self.nr.get(0x70):
            see[:] = True
        out = dot[:, :, :3].copy()
        out[see] = OWN
        front = (dot[:, :, 3] > 0) & ~see
        if self.nr[0x15] & 1 and sprites:
            spal = np.array([(a >> 5, a >> 2 & 7, (a & 3) << 1 | b & 1) for a, b in self.pal[6 if self.nr.get(0x43, 0) & 8 else 2]], np.uint8)
            for a in self.attr:
                if not a[3] & 0x80:
                    continue
                if a[2] & 0x0E or not a[4] & 0x80 or a[4] & 0x3E:
                    self.bad.append('a sprite mirrored, large or of 8 bits')
                x, y, n = a[0] + (a[2] & 1) * 256 - 32, a[1] + (a[4] & 1) * 256 - 32, (a[3] & 63) * 128 * 2 + (128 if a[4] & 0x40 else 0)
                p = np.frombuffer(bytes(self.pattern[n:n + 128]), np.uint8)
                p = np.stack((p >> 4, p & 15), 1).reshape(16, 16)
                y0, y1, x0, x1 = max(y, 0), min(y + 16, 192), max(x, 0), min(x + 16, 256)
                if y0 >= y1 or x0 >= x1:
                    continue
                p = p[y0 - y:y1 - y, x0 - x:x1 - x]
                on = (p > 0) & ~front[y0:y1, x0:x1]
                out[y0:y1, x0:x1][on] = spal[(a[2] >> 4) * 16 + p][on]
        return out, int(see.sum())


# ---- the look: the paintings and the original's steps ----------------------------------------------------------------------------

def _shade(rgb):
    """A painting's dots -> 0 to 7 each; the magenta the Next takes for see-through is one step less pure"""
    v = np.rint(np.asarray(rgb, float) * 7 / 255).astype(np.uint8)
    pure = (v[..., 0] == 7) & (v[..., 1] == 0) & (v[..., 2] >= 6)
    v[..., 1][pure] = 1
    return v


class Look:
    def __init__(self, paint, mem, game=None, missing=(), only=False):
        """missing: places (0 to 4) and pages whose picture does not come: the window shows the game's own screen, the figures over it;
        only: no painting at all, the painted figures over the game's own screen ("Enhanced colours")"""
        from PIL import Image
        op = lambda *n: Image.open(os.path.join(paint, *n))
        rgb = lambda *n: _shade(np.array(op(*n).convert('RGB')))
        self.mem = mem                               # the original's memory
        self.drawn = {}                              # the game swaps the graphics of two blocks at times: known by their bytes in the game file
        if game:
            for base, n, src in bj.RANGES:
                for a in range(n):
                    self.drawn.setdefault(bytes(game[src + 96 * a - 0x4000:][:96]), base + 96 * a)
        self.places = [rgb('places', 'p%d.png' % k) for k in range(1, 6)]
        page = lambda n: rgb('pages', n + '.png')[::6, ::6]
        have = lambda n: os.path.exists(os.path.join(paint, 'pages', n + '.png'))
        self.pages = {n: page(n if have(n) else 'scores') for n in ('menu', 'scores', 'name', 'bonus')}
        self.plate = page('over')
        self.plate_on = (np.array(op('pages', 'over.png').convert('RGB'))[::6, ::6] != np.array(op('pages', 'over.png').convert('RGB'))[0, 0]).any(2)
        self.panel = rgb('panel.png')
        self.lit = page('player_lit') if have('player_lit') else None
        cells = lambda n, w, h: (rgb(n), np.array(op(n)) != 255, w, h)
        self.fonts, self.icons = cells('fonts.png', 8, 8), cells('icons.png', 16, 16)
        self.letters = rgb('letters.png'), np.array(op('letters.png')) != 0
        js = lambda n: json.load(open(os.path.join(paint, n)))
        f, lab, plat = js('figures.json'), js('labels.json'), js('platforms.json')

        def block(dots, col):
            n = np.array([[int(c, 16) for c in r] for r in dots])
            c = _shade(np.array([(0, 0, 0)] + [tuple(q) for q in col]))
            return c[n], n > 0
        self.blocks = {int(k, 16): block(b['dots'], f['sets'][b['set']]) for k, b in f['blocks'].items()}
        self.labels = {int(k, 16): block(b, lab['colours']) for k, b in lab['labels'].items()}
        self.tiles = {(p, int(k, 16)): block(b, plat['shades'][str(p + 1)]) for k, b in plat['tiles'].items() for p in range(5)}
        # win: 'black', a number: the place, or a page's name
        self.missing, self.only, self.bare = set(missing), only, only
        self.calls = 0                               # of the game's colour cycle
        self.known = {}
        self.first = rgb('opening.png') if not only and 'opening' not in self.missing and os.path.exists(os.path.join(paint, 'opening.png')) else None
        self.title = False                           # the opening picture is on show, painted or not
        self.shown, self.where = False, set()
        self.fresh('black')
        self.active = None
        self.c = collections.Counter()

    def fresh(self, win):
        self.bare = self.only or win in self.missing or win == 'black' and self.bare   # a see-through window stays see-through at the clear
        self.win, self.text, self.over, self.figures, self.on = win, {}, None, {}, isinstance(win, int) and not self.bare
        self.steps = []                              # without a picture the platforms are sprites under all others
        self.shown = self.shown or win != 'black'
        self.turn = None                             # the colours stand still until the next step of the cycle
        self.bg = np.full((H, W, 3), OWN, np.uint8) if self.bare else np.zeros((H, W, 3), np.uint8) if win == 'black' else (self.places[win] if isinstance(win, int) else self.pages[win]).copy()

    # the original is about to run the instruction at pc
    def step(self, pc, R):
        m = self.mem
        w = lambda a: m[a] | m[a + 1] << 8
        if pc == 0xEC21:
            self.fresh('black')
            self.title, self.shown = False, not self.only
        elif pc == 0xC31F:
            self.fresh(m[0xFF7F] - 1)
        elif pc in PAGES:
            self.fresh(PAGES[pc])
        elif pc == 0xC362:
            self.text = {}
            self.on = isinstance(self.win, int)
        elif pc in (0xD8A8, 0xD8CF, 0xD8F5):
            if isinstance(self.win, int) and R[0] < 15:
                self.tile(R[0], *wrote_at(m, R))
        elif pc in (0xD6E3, 0xC860):
            self.figures[1, w(bj.SAVEP)] = self.figure(self.blocks, R)
        elif pc == 0xC68B:
            self.figures.pop((1, w(bj.SAVEP)), None)
        elif pc == 0xC6C4 and self.bare:
            pass                                     # the game draws its label itself
        elif pc == 0xC6C4:
            self.figures[1, w(bj.SAVEP)] = self.figure(self.labels, R)
        elif pc == 0xC742:
            self.figures.pop((1, w(bj.SAVEP)), None)
        elif pc == 0xD94B:
            k, s = (2, 11 - m[bj.CNT]), m[bj.ST]
            if s >= 3:
                self.figures.pop(k, None)
            elif s:
                self.figures[k] = self.figure(self.blocks, R)
        elif pc in (0xC457, 0xC48C):
            if self.bare:
                self.on = self.on and pc != 0xC457   # the game's own text, no sprites over it
            elif isinstance(self.win, int):
                self.over = 72 if pc == 0xC457 else 92
        elif pc == 0xEC4F:
            self.char(m[0xF211], m[0xF213], R[0] + 32, m[0xF214])
        elif pc == 0xED59:
            self.known['lives', m[0xFF74] >= 96] = m[0xFF73]
        elif pc == 0xEDAF:
            self.active = m[0xFF61]
        elif pc == 0xEBDA:
            if isinstance(self.win, str) and self.win != 'black' and not self.bare:
                self.calls += 1
                self.turn = self.calls % 40 // 4

    def figure(self, table, R):
        m = self.mem
        x, y, g = m[bj.XNEW], m[bj.YNEW], (m[bj.GFX] | m[bj.GFX + 1] << 8) + 48 * (m[bj.XNEW] & 6)
        if table is self.blocks and g in (0x887A, 0x995A):
            g = self.drawn.get(bytes(m[g:g + 96]), g)
        if g not in table:
            self.c['graphics without a painting %04X' % g] += 1
            return None
        self.c['figures'] += 1
        k = R[24], x & 7, y & 7                      # the original draws at a byte's edge and on even lines: seen at its first drawing of each kind
        if k not in self.where:
            self.where.add(k)
            self.c['places seen'] += 1
            if wrote_at(m, R, old=False) != (x & 0xF8, y & 0xFE):
                self.c['a figure is not where it is taken to be!'] += 1
        return (x & 0xF8, y & 0xFE) + table[g]

    def tile(self, t, x, y):
        c, on = self.tiles[0 if self.bare else self.win, 0x7AA0 + 6 * t]
        if self.bare:
            self.steps.append((x, y, c, on))
        else:
            self.put(self.bg, x, y, c, on)
        self.c['tiles'] += 1

    @staticmethod
    def put(img, x, y, c, on):
        h, w = on.shape
        y1, x1 = min(y + h, img.shape[0]), min(x + w, img.shape[1])
        if y < y1 and x < x1:
            on = on[:y1 - y, :x1 - x]
            img[y:y1, x:x1][on] = c[:y1 - y, :x1 - x][on]

    def char(self, row, col, code, attr):
        if col >= 26:
            if row in (2, 20):
                self.known['digits', row] = True
            return
        if self.win == 'black' or self.bare or self.over is not None:
            return
        chosen = 17 + self.mem[0xF235]
        a = (0 if isinstance(self.win, int) else
             {'menu': 2 if attr == 0x46 and row == chosen and col >= 4 else 0 if attr == 0x46 else 1,
              'scores': 2 if attr == 0x47 else 0 if row < 11 or row % 2 == 0 else 1,
              'name': {0x47: 2, 3: 1}.get(attr, 0),
              'bonus': {0x46: 0, 4: 1}.get(attr, 2)}[self.win])
        if code == 32:
            if not isinstance(self.win, int):
                self.text.pop((row, col), None)
        else:
            self.text[row, col] = code, a
        self.c['letters'] += 1

    def glyph(self, code, a):
        """-> colours, on, which of its dots are the alphabet's shade 1 to 5 (0: black)"""
        order = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ.,!?-:\''
        rgb, on = self.letters
        k = order.find(chr(code).upper())
        c = (slice(16 * a + 8 * (k // 32), 16 * a + 8 * (k // 32) + 8), slice(8 * (k % 32), 8 * (k % 32) + 8)) if k >= 0 else None
        five = [tuple(next(v for v in rgb[16 * a + y, :8] if v.any())) for y in range(1, 6)]
        if c:
            c, on = rgb[c], on[c]
        else:                                        # a sign the paintings lack: lines of six bits, black round them, the letters' shades
            bits = bytes.fromhex(pp.SIGNS.get(chr(code), '00' * 6))
            body = np.zeros((10, 10), bool)
            for y, v in enumerate(bits):
                for x in range(6):
                    body[y + 2, x + 2] = v >> (5 - x) & 1
            near = np.zeros((10, 10), bool)
            for i in (-1, 0, 1):
                for j in (-1, 0, 1):
                    near |= np.roll(np.roll(body, i, 0), j, 1)
            c = np.zeros((8, 8, 3), np.uint8)
            for y in range(1, 7):
                c[y][body[y + 1, 1:9]] = five[y - 1] if y < 6 else five[1]
            on = near[1:9, 1:9]
        shade = np.zeros((8, 8), int)
        for k, v in enumerate(five):
            shade[(c == v).all(2) & on] = k + 1
        return c, on, shade, five

    def picture(self, sprites=True):
        """-> the 256 x 192 dots, which of them are known"""
        out, sure = np.zeros((H, 256, 3), np.uint8), np.ones((H, 256), bool)
        win = self.bg.copy()
        out[:, :W] = win
        out[:, W:] = self.panel_now(sure)
        if sprites and self.on:
            for q in self.steps:
                self.put(out, *q)
        if sprites and self.on:                      # a figure at the right edge has dots in the panel's first column, as in the original
            for k in sorted(self.figures):
                if self.figures[k]:
                    self.put(out, *self.figures[k])
        win = out[:, :W]
        for (row, col), (code, a) in self.text.items():
            c, on, shade, five = self.glyph(code, a)
            if a == 1 and self.turn is not None:
                c = c.copy()
                for k in range(5):
                    c[shade == k + 1] = five[(k + self.turn) % 5]
            if self.win == 'name' and a == 2 and code == ord('^') and self.turn is not None and self.calls % 40 >> 2 & 1:
                c = c * 0
            self.put(win, 8 * col, 8 * row, c, on)
        if self.over is not None:
            self.put(win, 40, self.over, self.plate, self.plate_on)
        return out, sure

    def panel_now(self, sure):
        if self.only:
            return np.full((H, 48, 3), OWN, np.uint8)
        pan = self.panel.copy()
        for k, y in enumerate((8, 152)):
            if self.active == k + 1:
                pan[y:y + 8, 1:47] = self.lit[8 * k:8 * k + 8]
        m = self.mem
        for k, row in enumerate((2, 20)):
            for x in range(6):
                a = 0x4000 | (row & 24) << 8 | (row & 7) << 5 | 26 + x
                b = bytes(m[a + 256 * j] for j in range(8))
                n = next((n for n in range(10) if b == bytes(m[0x8FFA + 8 * (16 + n):][:8])), None)
                if n is not None:
                    c, on = self.fonts[0][8 * k:8 * k + 8, 8 * n:8 * n + 8], self.fonts[1][8 * k:8 * k + 8, 8 * n:8 * n + 8]
                    self.put(pan, 8 * x, 8 * row, c, on)
                elif any(b):
                    sure[8 * row:8 * row + 8, 208 + 8 * x:216 + 8 * x] = False
                    self.c['a digit half drawn'] += 1
            if ('digits', row) not in self.known:
                sure[8 * row:8 * row + 8, 208:] = False
            y = 24 + 144 * k
            for x in range(3):
                b = [m[0x4000 | (v & 0xC0) << 5 | (v & 7) << 8 | (v & 0x38) << 2 | 26 + 2 * x + i] for v in range(y, y + 16) for i in (0, 1)]
                if any(b) and m[0x5800 + 4 * y + 26 + 2 * x]:         # black on black: not there
                    self.put(pan, 16 * x, y, self.icons[0][:16, 16 * k:16 * k + 16], self.icons[1][:16, 16 * k:16 * k + 16])
            if ('lives', k) not in self.known:
                sure[y:y + 16, 208:] = False
        if self.active is None:
            sure[8:16, 208:] = sure[152:160, 208:] = False
        return pan


FEWER = {0xEC4F: 2}                                 # instructions of the original a site's jump stands for, beyond the first
PAGES = {0xE927: 'menu', 0xE94C: 'scores', 0xE80B: 'name', 0xECFC: 'bonus'}
STEPS = frozenset(PAGES) | {0xEC21, 0xC31F, 0xC362, 0xD8A8, 0xD8CF, 0xD8F5, 0xD6E3, 0xC860, 0xC68B, 0xC6C4, 0xC742, 0xD94B, 0xC457, 0xC48C, 0xEC4F, 0xED59,
                            0xEDAF, 0xEBDA}


def wrote_at(mem, R, old=True):
    """The first dot of what the original's routine writes, called with these registers: seen, not computed. old False: with nothing to wipe"""
    from .sk import rw_simulator
    if not hasattr(wrote_at, 'sim'):
        wrote_at.sim = rw_simulator()(bytearray(65536), {})
    s = wrote_at.sim
    at = set()
    for mark in (0x55, 0xAA):
        s.memory[:] = mem
        s.memory[0x4000:0x5800] = bytes((mark,)) * 6144
        if not old:
            s.memory[bj.XOLD], s.memory[bj.YOLD] = s.memory[bj.XNEW], s.memory[bj.YNEW]
        s.registers[:] = R
        sp = R[12]
        while not (s.registers[24] == R[24] + 3 and s.registers[12] == sp):
            s.opcodes[s.memory[s.registers[24]]]()
        at |= {a for a in range(0x4000, 0x5800) if s.memory[a] != mark}
    y, x = min(((a >> 5 & 0xC0) | (a >> 8 & 7) | (a >> 2 & 0x38), (a & 31) * 8) for a in at)
    return x, y


# ---- the run ---------------------------------------------------------------------------------------------------------------------

class Seen(Exception):
    """The first difference, where that is all that is asked"""


class Run:
    def __init__(self, patch, ram, files, paint, keys=None, irq=None, seen=None, first=False, **look):
        """keys: a function (port) -> what the keyboard gives, where no recording says it; irq: a random.Random: interrupts at places of its
        choice inside the hooks that run with interrupts on; seen: called at each frame's end instead of the comparison with the paintings;
        first: stop at the first difference"""
        self.seen, self.first = seen, first
        self.keys, self.irq, self.visits, self.serve, self.due = keys, irq, [0, 0], {}, None
        self.patch, self.c, self.ex, self.n = patch, collections.Counter(), collections.defaultdict(list), 0
        ram = bytes(ram)
        from .build import rom48
        rom = rom48()
        Sim = bj._rw()
        self.o, self.p = Sim(bytearray(rom) + bytearray(ram), {}), Sim(bytearray(rom) + bytearray(ram), {})
        if patch.page is None:
            patch.fill(lambda a: ram[a - 0x4000])
        if not patch.extra_banks:
            raise ValueError('the patch has not been applied')
        self.nx = Next(self.p, patch, files)
        self.feed = [0, 0]
        self.beep = [], []                           # what each of the two sends to the loudspeaker
        self.waits, self.later = False, None         # the build is in a wait; an interrupt of it is still to come: behind so many instructions of a hook
        self.data = b''
        o_, p_ = self, self

        class Orig:
            def read_port(s, r, port):
                return o_.input(0, port)

            def write_port(s, r, port, v, *x):
                if not port & 1:
                    o_.beep[0].append(v)

        class Pain:
            def read_port(s, r, port):
                return p_.input(1, port) if not p_.inside else p_.nx.inp(port)

            def write_port(s, r, port, v, *x):
                if p_.inside:
                    p_.nx.out(port, v)
                elif not port & 1:
                    p_.beep[1].append(v)
        self.inside = False
        self.o.set_tracer(Orig())
        self.p.set_tracer(Pain())
        self.lo, self.hi = bj.ROM_ORG, patch.regblock
        for a, _old, new in patch.sites:
            self.p.memory[a:a + len(new)] = new
        self.site_bytes = {a + k for a, _old, new in patch.sites for k in range(len(new))} | {bj.TILEC}
        self.dead, self.called, self.back, self.ahead = set(), None, None, 0
        self.look = Look(paint, self.o.memory, patch.game, **look)
        self.at_site = {a for a, _old, _new in patch.sites}
        self.fewer = {a: n for a, n in FEWER.items() if a in self.at_site}
        self.tune = getattr(patch, 'music', False) and mc.Tune(patch.score)       # what the original has the AY play
        self.ways = (self.nx.music['rom'], self.nx.music['rom_end']) if self.tune else (0, 0)
        self.nx.keys = lambda port: self.keys(port) if self.keys else 0xBF
        self.fewer.update({a: n for a, n in mc.FEWER.items() if self.tune})
        self.look.title = ram[:6912] == patch.game[:6912]
        self.quiet = {a: old[1:3] for a, old, _new in patch.sites if old[0] == 0x11}   # LD DE,nn: behind the hook nothing but DE is new
        self.before = None
        self.stale = {}                              # BC' and what the original had there: dead values, see frame()
        self.setup(ram)

    def input(self, i, port):
        if self.keys:
            return self.keys(port)
        v = self.data[self.feed[i]] if self.feed[i] < len(self.data) else 0xBF
        self.feed[i] += 1
        return v

    def fail(self, k, *info):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 4:
            self.ex[k].append((self.n,) + info)
        if self.first:
            e = Seen(k)
            e.run = self
            raise e

    def watch(self, what, gone=True):
        """From the start-up's call to the first clear, at every change of what is seen: the painted opening picture; black before it, and, when the
        first clear takes it away (gone), after it"""
        nx, first = self.nx, self.look.first
        if not nx.l2on:
            if not gone or any(self.p.memory[0x5800:0x5B00]):
                self.fail('the game\'s own opening picture is to be seen', what)
            return
        got, _own = nx.picture()
        self.c['the opening picture compared at a change'] += 1
        if (got == first).all():
            self.c['the opening picture is on show'] += 1
        elif gone and not self.starting and not got[:, :W].any():
            nx.guard = None                          # it has gone: the window is black, the panel is the next picture's
        else:
            self.fail('the opening picture is not the painting', int((got != first).any(2).sum()), what)

    def setup(self, ram):
        """The start-up's own call, its page at slot 6, before the game runs"""
        nx, R, m = self.nx, self.p.registers, self.p.memory
        cells = slice(0x5800, 0x5B00)
        if self.patch.painted:
            m[cells] = bytes(768) if self.patch.dark else self.patch.game[0x1800:0x1B00]
            if self.look.first is not None:
                nx.guard = self.watch
        keep = list(R)
        code = self.patch.stub_extra
        nx.pages[20], nx.pages[21] = bytearray(8192), bytearray(8192)
        nx.pages[20][0x1000:0x1000 + len(code)] = code[:0x1000]
        nx.home = nx.home[:6] + [20, 21]
        nx.slot(6, 20)
        nx.slot(7, 21)
        nx.pages[24] = bytearray(nx.alt[0x2000:])    # the ROM's upper half, which the start-up copies after this call
        nx.pages[26][1024:1024 + len(PATH) + 1] = PATH.encode() + b'\0'
        nx.nr[0x8C] = 0xC0
        R[12], R[24], R[26] = 0xDFF0, self.patch.setup_call, 0          # the stub's stack: its own page, slot 6
        m[0xDFF0:0xDFF2] = b'\x00\xDF'
        n, self.inside, self.starting = 0, True, True
        while R[24] != 0xDF00:
            nx.step()
            n += 1
            if nx.guard and not nx.l2on and m[0x5800 + 767]:
                self.fail('the game\'s own opening picture is to be seen', 'the start-up')
                nx.guard = None
            if n > 30000000:
                raise RuntimeError('the set-up does not come back: PC %04X' % R[24])
        self.inside = self.starting = False
        nx.alt = nx.alt[:0x2000] + bytes(nx.pages[24])
        m[0x2000:0x4000] = nx.alt[0x2000:]
        nx.home[6:] = [0, 1]
        nx.slot(6, 0)
        nx.slot(7, 1)
        self.settled('the set-up')
        nx.nr[0x8C] = nx.mode = 0x80
        nx.nr[7] = 0
        if self.patch.painted:
            if bytes(m[cells]) != self.patch.game[0x1800:0x1B00]:
                self.fail('the colours of the game\'s own opening picture are not back')
            m[cells] = ram[0x1800:0x1B00]
            if nx.l2on != (self.look.first is not None):
                self.fail('the opening picture is %s' % ('on show' if nx.l2on else 'not on show'))
            if self.look.first is not None:
                self.watch('the set-up\'s end', gone=False)
        if not self.look.title:                      # the run begins later: the first clear has been
            nx.l2on, nx.guard, nx.nr[0x12], nx.nr[0x43] = False, None, 24, 0x10
            nx.pages[27][9] = 0
            if self.tune:                            # and the first menu, which puts the way in at 0x0038
                self.tune.menu = True
                nx.alt = nx.alt[:0x38] + b'\xC3' + self.nx.music['s_int'].to_bytes(2, 'little') + nx.alt[0x3B:]
                m[0x38:0x3B] = nx.alt[0x38:0x3B]
        R[:] = keep
        nx.t = [0] * 4

    def settled(self, what):
        nx = self.nx
        if nx.map != nx.home or nx.nr[7] & 3 or nx.nr[0x8C] != nx.mode or nx.nr[0x0A] & 0x10:
            self.fail('not given back', what, list(nx.map), nx.nr[7], nx.nr[0x8C], nx.nr[0x0A])
        if nx.bad:
            self.fail('the machine: ' + nx.bad[0], what)
            nx.bad.clear()
        if nx.card.bad:
            self.fail('the card: ' + str(nx.card.bad[0])[:100], what)
            nx.card.bad.clear()
        if nx.card.open:
            self.fail('the pack is left open', what)
            nx.card.open.clear()

    def frame(self, fr=None, fetch=None):
        """One frame of both games"""
        o, p, nx, look = self.o, self.p, self.nx, self.look
        Ro, Rp, mo, mp, ops = o.registers, p.registers, o.memory, p.memory, o.opcodes
        self.n += 1
        fc = fetch
        while fc > 0:
            pc = Ro[24]
            if self.irq and Ro[26] and pc in self.at_site:
                self.taken(0, pc)
            if pc in STEPS:
                self.c['step %04X' % pc] += 1
                look.step(pc, Ro)
            if self.tune and pc in mc.STEPS:
                self.tune.step(pc, Ro, mo, nx.keys)
            op = mo[pc]
            if op in (0xDD, 0xFD):
                r0 = Ro[15]
                ops[op]()
                fc -= 2 - ((Ro[15] ^ r0) % 2)
            else:
                ops[op]()
                fc -= 2 if op in (0xCB, 0xED) else 1
        self.last_o, over = pc, fc
        fc, ops, lo, hi, dead = fetch + self.ahead, p.opcodes, self.lo, self.hi, self.dead
        wlo, whi = self.ways
        while fc > 0 or lo <= Rp[24] < hi or wlo <= Rp[24] < whi:           # (a site's jump last: its hook belongs to the frame)
            pc = Rp[24]
            if self.before and pc == self.before[0]:
                want = self.before[1][:4] + [self.before[2][1], self.before[2][0]] + self.before[1][6:]
                self.c['hooks over LD DE,nn'] += 1
                bad = [i for i in bj.CMP if i != 24 and Rp[i] != want[i]]
                if bad:
                    self.fail('a hook changes a register', bad, hex(pc))
                self.before = None
            if pc in self.quiet:
                self.before = pc + 3, list(Rp), self.quiet[pc]
            if self.tune and pc in mc.BEGINS | mc.ENDS:
                self.waits = pc in mc.BEGINS
            if self.irq and Rp[26] and pc in self.at_site and not self.waits:
                self.taken(1, pc)
            if pc < 0x4000 and (lo <= pc < hi or wlo <= pc < whi or nx.map[0] != 255):
                was, n, way = Rp[15], 0, wlo <= pc < whi
                self.inside = True
                nx.fixed = False
                if self.back and pc == self.back[0]:     # behind the game's routine that a hook called: the speed is the one that hook found
                    found, self.back = self.back[1], None
                elif nx.nr[7] & 3 == 0 and not self.back:
                    found = nx.nr[7] = self.n % 3        # the speed the player may have chosen: another one each frame
                else:
                    found = nx.nr[7] & 3
                if way:
                    nx.sel = chosen = self.n * 5 & 127
                while nx.ours(lo, hi):
                    nx.step()
                    if self.later is not None and n >= self.later and Rp[26]:
                        self.sounds('inside a hook')
                    if self.due and n >= self.due[0] and Rp[26]:
                        was = self.served(pc, was)
                    if nx.map[7] == 1 and Rp[12] >= 0x5800:
                        dead.add(Rp[12])
                        dead.add(Rp[12] + 1)
                    n += 1
                    if n > 6000000:
                        self.fail('a hook does not come back', hex(pc))
                        raise RuntimeError('hook')
                self.inside = False
                if way and nx.sel != chosen:
                    self.fail('another NextReg is chosen', nx.sel, chosen)
                if self.due and pc < 0x4000:
                    was = self.served(pc, was)
                Rp[15] = was
                self.lower(dead)
                self.called = None
                back = mp[Rp[12]] | mp[Rp[12] + 1 & 65535] << 8
                if lo <= back < hi and nx.nr[7] & 3 == 3 and nx.map == nx.home:
                    self.back = back, found
                    self.called = Rp[12]             # a game's routine the hook calls at 28 MHz: what it leaves on the stack lies four bytes lower
                    continue
                if nx.nr[7] & 3 != found and not (nx.fixed and nx.nr[7] & 3 == 0):
                    self.fail('the speed is not given back', hex(pc), nx.nr[7] & 3, found)
                kept, nx.nr[7] = nx.nr[7], 0
                if nx.map != nx.home or nx.bad or nx.card.bad or nx.card.open or nx.nr[0x0A] & 0x10:
                    self.settled(hex(pc))
                    for k in range(8):
                        nx.slot(k, nx.home[k])
                if self.back:                        # a hook inside the game's routine that another one called
                    nx.nr[7] = kept
                continue
            op = mp[pc]
            fc -= self.fewer.get(pc, 0)
            if op in (0xDD, 0xFD):
                r0 = Rp[15]
                ops[op]()
                fc -= 2 - ((Rp[15] ^ r0) % 2)
            else:
                ops[op]()
                fc -= 2 if op in (0xCB, 0xED) else 1
        self.last_p, self.ahead = pc, fc - over
        if not look.title:
            nx.guard = None
        if self.ahead:                               # it ends inside the instructions a site's jump stands for: the next one tells
            self.c['frames ending inside a site'] += 1
            return
        # (behind the character's site, 0xEC53, the game loads DE next and BC at 0xEC64)
        wait = self.tune and self.tune.wait          # interrupts are on in the build, in IM 1
        if wait and (Rp[26], Rp[27], Ro[26], Ro[27]) != (1, 1, 0, 2):
            self.fail('a wait without its interrupts', Rp[26], Rp[27], Ro[26], Ro[27], hex(Rp[24]))
        diff = [i for i in bj.CMP if Ro[i] != Rp[i] and not (wait and i in (26, 27)) and not (0xEC53 <= Ro[24] <= (0xEC64 if i < 4 else 0xEC53) and 2 <= i <= 5) and not (i == 12 and self.called and Ro[12] == Rp[12] + LOWER)]
        # BC': the last mask and graphics a plot read, here the blank figure's; the clash fix has it too. The game's EXX can carry
        # that very pair to BC (the picture unpacker, 0xE709, which reads B after loading it and C never): nothing else may differ there
        self.stale.update({i: (Ro[i], Rp[i]) for i in diff if i in (18, 19)})
        if diff and all(i in (18, 19) or i in (2, 3) and self.stale.get(i + 16) == (Ro[i], Rp[i]) for i in diff):
            self.c['BC or BC\' differs at a frame end (dead)'] += 1
        elif diff:
            self.fail('registers differ', diff, [Ro[i] for i in diff], [Rp[i] for i in diff], hex(Ro[24]))
        self.lower(dead)
        if mo[0x5800:] != mp[0x5800:]:
            bad = [a for a in range(0x5800, 65536) if mo[a] != mp[a] and a not in self.site_bytes and a not in dead]
            if bad:
                self.fail('memory differs', len(bad), [hex(a) for a in bad[:4]], hex(Ro[24]))
        self.lower(dead)
        dead -= set() if self.called else {a for a in dead if mo[a & 65535] == mp[a & 65535]}
        if self.later is not None:
            self.sounds('behind the hooks')
        if self.beep[0] != self.beep[1]:
            self.fail('the loudspeaker', len(self.beep[0]), len(self.beep[1]))
        for q in self.beep:
            q.clear()
        if self.tune:
            self.heard()
        (self.seen or Run.compare)(self)

    def heard(self):
        t, nx = self.tune, self.nx
        if nx.ay != t.due:
            k = next((k for k, (a, b) in enumerate(zip(nx.ay, t.due)) if a != b), min(len(nx.ay), len(t.due)))
            self.fail('the AY', 'tune %d, frame %d' % (t.now, t.n), len(nx.ay), len(t.due), nx.ay[k:k + 3], t.due[k:k + 3])
        nx.ay.clear()
        t.due.clear()
        t.frame()

    def compare(self, sprites=True):
        look = self.look
        if look.title and self.patch.painted:
            if look.first is not None:
                self.watch('a frame\'s end', gone=False)
                self.c['frames of the opening picture'] += 1
            elif self.nx.l2on or self.p.memory[0x4000:0x5B00] != self.o.memory[0x4000:0x5B00]:
                self.fail('the game\'s own opening picture is not there')
            else:
                self.c['frames of the game\'s own opening picture'] += 1
            return
        if not look.shown:                           # nothing of the build's is on show before its first picture
            self.c['frames before the first picture'] += 1
            return
        got, _own = self.nx.picture(sprites)
        want, sure = look.picture(sprites)
        d = (got != want).any(2) & sure
        self.c['frames'] += 1
        pc = self.o.registers[24]
        self.c['frames of ' + ('a place' if isinstance(look.win, int) else look.win)] += 1
        if d.any() and self.busy(pc, d):
            return
        if d[:, :W].any():
            ys, xs = np.nonzero(d[:, :W])
            self.fail('the window is not the painting', int(d[:, :W].sum()), (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())), str(look.win), hex(pc),
                      [int(v) for v in got[ys[0], xs[0]]], [int(v) for v in want[ys[0], xs[0]]])
        elif d.any():
            ys, xs = np.nonzero(d)
            self.fail('the panel is not the painting', int(d.sum()), (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())), hex(pc))
        else:
            self.c['frames as painted'] += 1

    def busy(self, pc, d):
        """The frame ends while the original draws in the panel: at the level's start it clears it first, the build has the painting there"""
        if d[:, :W].any():
            return False
        m, sp = self.o.memory, self.o.registers[12]
        ret = {m[a & 65535] | m[a + 1 & 65535] << 8 for a in range(sp, sp + 24, 2)} | {pc}
        if any(0xC322 <= a <= 0xC344 or 0xEC38 <= a <= 0xEC4E or 0xED10 <= a <= 0xEE33 for a in ret):
            self.c['frames ending while the panel is drawn'] += 1
            return True
        return False

    def taken(self, i, pc):
        """A site's turn with interrupts on: for some of them the original takes an interrupt right before it, the build inside its hook"""
        self.visits[i] += 1
        n = self.visits[i]
        if i == 0:
            if self.irq.random() < 0.3:
                R, m = self.o.registers, self.o.memory
                sp, r0 = R[12], R[15]
                self.o.accept_interrupt(R, m, pc)
                if self.tune:
                    self.tune.step(0x38, R, m, self.nx.keys)
                while not (R[24] == pc and R[12] == sp):
                    self.o.opcodes[m[R[24]]]()
                self.serve[n] = int(self.irq.random() ** 2 * 900), R[15] - r0
        elif n in self.serve:
            self.due = self.serve.pop(n)

    def served(self, pc, was):
        """The interrupt that is due comes now, between two instructions of a hook -> R as the original has it"""
        R, m = self.p.registers, self.p.memory
        at, sp = R[24], R[12]
        if not self.p.accept_interrupt(R, m, self.nx.last):
            return was
        self.dead.update(range(sp - 60, sp))
        self.c['interrupts inside a hook'] += 1
        self.c['of them with the hooks\' page there'] += self.nx.map[0] != 255
        within, self.inside, n = self.inside, False, 0
        while not (R[24] == at and R[12] == sp):
            self.inside = bool(self.tune) and self.nx.ours(self.lo, self.hi)     # the ports of the music's hook are the Next's, the ROM's are the game's
            self.nx.step()
            n += 1
            if n > 100000:
                raise RuntimeError('an interrupt does not come back')
        self.inside = within
        was = was & 0x80 | was + self.due[1] & 0x7F
        self.due = None
        return was

    def lower(self, dead):
        if self.called:
            dead.update(range(self.called - 24, self.called + LOWER))

    def sounds(self, where):
        """An interrupt of a wait: the build's alone"""
        R, m, nx, self.later = self.p.registers, self.p.memory, self.nx, None
        at, sp, was, n, within, state = R[24], R[12], R[15], 0, self.inside, (list(nx.map), nx.nr[7], nx.sel)
        if not self.p.accept_interrupt(R, m, 0):
            self.fail('a wait does not take its interrupt', where)
            return
        self.inside = True
        while not (R[24] == at and R[12] == sp) and n < 100000:
            self.dead.update((R[12], R[12] + 1))
            nx.step()
            n += 1
        self.inside, R[15] = within, was
        self.c['frames of music in a wait, ' + where] += 1
        if (list(nx.map), nx.nr[7], nx.sel) != state:
            self.fail('a wait\'s interrupt leaves pages, speed or the chosen NextReg changed', where)

    def interrupt(self):
        if self.tune and self.p.memory[0x38] == 0xC3:
            self.fewer[0x38] = 2                     # PUSH AF, PUSH HL, LD HL,(0x5C78)
        if self.tune and self.tune.wait:
            self.tune.tick(self.nx.keys)
            self.p.registers[25] = self.o.registers[25] = 0
            if self.irq and self.tune.bonus and self.irq.random() < 0.5:         # the painted hooks run there: it comes inside one
                self.later = int(self.irq.random() ** 2 * 60)
            else:
                self.sounds('at a frame\'s end')
            return
        for s in (self.o, self.p):
            R, m = s.registers, s.memory
            R[25] = 0
            if R[26]:
                if m[self.last_o if s is self.o else self.last_p] == 0x76:
                    R[24] = R[24] + 1 & 65535
                s.accept_interrupt(R, m, 0)


def applied(p, z80):
    """The patch applied to the game file, with what the check needs of it"""
    from skoolkit.snapshot import Snapshot
    ram = bytes(Snapshot.get(z80).ram(-1))

    class Snap:
        is128 = False
        banks = {5: bytes(ram[:16384]), 2: bytes(ram[16384:32768]), 0: bytes(ram[32768:49152])}
    p.apply(Snap())
    p.game = ram
    return p


def tunes(prof):
    """-> the score of "Atari ST music", its page"""
    score, h = mu.Music(os.path.join(mu.folder(), mu.FILE)), prof['music_hooks']
    return score, score.page({k: int(v, 16) for k, v in h['syms'].items()}, bytes.fromhex(h['mus']))


def painted_patch(z80, paint, pack=None, prof=None, music=False, **how):
    """-> the patch as the engine builds it with the line on, applied; the pack. music: with "Atari ST music" too"""
    if pack is None:
        pack, _made = pp.picture_pack(paint, bj.RANGES)
    prof = prof or bj.load_profile()
    how = {'painted': True, **how}
    if music:
        score, how['tunes'] = tunes(prof)
    p = applied(bj.BombJackPatch(prof, pack_page=pp.reader_page(prof['pack_hooks']), music=music, **how), z80)
    p.score = music and score
    return p, pack


def at_frame(rzx, n, cache=None):
    """The original alone up to the end of the recording's frame n -> its memory from 0x4000 on, registers"""
    import pickle
    f = cache and os.path.join(cache, '%s_%d.pkl' % (os.path.basename(rzx)[:-4], n))
    if f and os.path.exists(f):
        with open(f, 'rb') as g:
            return pickle.load(g)
    from .build import rom48
    from .machine import Machine
    snap, rec = bj.recording(rzx)
    sim = bj._rw()(bytearray(rom48()) + bytearray(snap.ram(-1)), {})
    R, m, ops = sim.registers, sim.memory, sim.opcodes
    R[:] = list(Machine(snap).sim.registers)
    at = [0]

    class In:
        def read_port(s, r, port):
            at[0] += 1
            return rec.data[at[0] - 1]

        def write_port(s, *a):
            pass
    sim.set_tracer(In())
    k = 0
    for fr in rec.frames:
        if not fr.fetch_counter:
            continue
        if k == n:
            break
        k += 1
        at[0], fc = fr.start, fr.fetch_counter
        while fc > 0:
            pc = R[24]
            op = m[pc]
            if op in (0xDD, 0xFD):
                r0 = R[15]
                ops[op]()
                fc -= 2 - ((R[15] ^ r0) % 2)
            else:
                ops[op]()
                fc -= 2 if op in (0xCB, 0xED) else 1
        R[25] = 0
        if R[26]:
            if m[pc] == 0x76:
                R[24] = R[24] + 1 & 65535
            sim.accept_interrupt(R, m, 0)
    out = bytes(m[0x4000:]), list(R)
    if f:
        with open(f, 'wb') as g:
            pickle.dump(out, g)
    return out


def play(rzx, stop=None, patch=None, pack=None, paint=None, on_frame=None, most=12, z80=None, first=0, cache=None):
    """A recording, from its frame `first` on -> the Run"""
    from .machine import Machine
    paint = paint or pp.folder()
    snap, rec = bj.recording(rzx)
    if patch is None:
        patch, pack = painted_patch(z80 or os.path.join(os.path.dirname(rzx), 'bomb_jack.z80'), paint, pack)
    ram, regs = at_frame(rzx, first, cache) if first else (bytes(snap.ram(-1)), list(Machine(snap).sim.registers))
    r = Run(patch, ram, {PATH: pack}, paint)
    r.o.registers[:] = regs
    r.p.registers[:] = regs
    r.data = rec.data
    for fr in [fr for fr in rec.frames if fr.fetch_counter][first:]:
        r.feed[:] = [fr.start, fr.start]
        try:
            r.frame(fetch=fr.fetch_counter)
        except (RuntimeError, IndexError, ValueError) as e:
            r.fail('stopped', str(e))
            break
        if r.feed != [fr.end, fr.end]:
            r.fail('IN values not used up', r.feed[0] - fr.start, r.feed[1] - fr.start, fr.end - fr.start)
            break
        r.interrupt()
        if on_frame:
            on_frame(r)
        if stop and r.n >= stop or sum(v for k, v in r.c.items() if k.endswith('!')) > most:
            break
    r.c.update({'look: ' + k: v for k, v in r.look.c.items()})
    return r


# ---- broken builds ---------------------------------------------------------------------------------------------------------------

def variant(edits):
    """The profile with the assembler's text changed: edits (file, old text, new text), each old text there once"""
    import copy
    import shutil
    import tempfile
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
    sys.path[:0] = [os.path.join(root, 'tools'), os.path.join(root, 'tools', 'sjasmplus')]
    import asm2profile
    import sjasm
    prof = copy.deepcopy(bj.load_profile())
    with tempfile.TemporaryDirectory() as tmp:
        for f in os.listdir(os.path.join(root, 'asm')):
            if f.startswith('bomb_jack') and f.endswith('.asm'):
                shutil.copy(os.path.join(root, 'asm', f), tmp)
        shutil.copytree(os.path.join(root, 'asm', 'lib'), os.path.join(tmp, 'lib'))
        for f, old, new in edits:
            q = os.path.join(tmp, 'bomb_jack_%s.asm' % f)
            with open(q) as g:
                text = g.read()
            if text.count(old) != 1:
                raise ValueError('%s: %d times in %s' % (old, text.count(old), f))
            with open(q, 'w') as g:
                g.write(text.replace(old, new))
        for k, f in (('painted_hooks', 'painted'), ('pack_hooks', 'pack'), ('music_hooks', 'music')):
            blocks, syms = asm2profile.assemble(os.path.join(tmp, 'bomb_jack_%s.asm' % f), sjasm.find())
            for b, v in blocks.items():
                prof[k][b] = v.hex()
            for n in prof[k]['syms']:
                prof[k]['syms'][n] = '%04X' % syms[n]
    return prof


def main(argv):
    paint = pp.folder()
    rzx, stop = argv[0], int(argv[1]) if len(argv) > 1 else None
    r = play(rzx, stop, paint=paint)
    bad = {k: v for k, v in r.c.items() if k.endswith('!')}
    print(os.path.basename(rzx), r.n, 'frames', 'PASS' if not bad else 'FAIL %s' % bad)
    for k, v in sorted(r.c.items()):
        print('   ', k, v)
    for k, v in r.ex.items():
        for q in v:
            print('    !', k, q)
    print('    the hooks: T at 3.5, 7, 14, 28 MHz', r.nx.t)
    return not bad


if __name__ == '__main__':
    sys.exit(0 if main(sys.argv[1:]) else 1)
