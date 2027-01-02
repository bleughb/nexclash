"""Rastan painted: the check of the menu line Painted scenery (nexclash/rastan.py runs it), with made-up pictures: the paintings are the owner's and never in
this repository.

made_up() writes a folder as rastan_scene.make takes it, for the part a recording has in memory: every block of the level a picture of its own, some with
see-through dots, a backdrop, a painted figure for two of three of the pictures the states show, a panel and letters, the pages outside play. The build's own reader reads the pack
made of it from a simulated card, into the pages of a 1 MB or a 2 MB Next. Then the recorded updates go on in the original and in the painted build side by
side. Outside play the game's own code goes from page to page (walk). What has to be seen comes from the folder's pictures and the original's memory alone (class Seen), never from the pack or the hooks.

    python -m nexclash.rastan_scene_check RZX ... [--each 40] [--folder THE_PAINTINGS]"""
import argparse
import json
import os
import random
import re
import sys
import tempfile
import zlib
from collections import Counter

import numpy as np

from . import hooklib, hwaddr, nxb, nxbreader, rastan, rastan_scene as scene
from .rastan import BASE, COPIED, DONE, ENDS, KINDS, PART, S, SP0, TOP, go

CARD = 'c:/games/rastan.nxb'
ROM, SMALL_NEXT, BIG_NEXT = 255, 96, 224        # how many 8K pages a Next with 1 MB and with 2 MB has for programs
PROBE = bytes([0x36, 0x5A, 0x7E, 0x36, 0xA5])   # the reader's look for the second megabyte: LD (HL),n / LD A,(HL) / LD (HL),n
SMALL_PAGES = [*range(16, 24), *range(27, 32), *range(56, 84)]          # where a 1 MB Next holds a part's pictures
LAYER2 = range(86, 96)                          # two pictures of the view and the panel between them; outside play a page's picture and the reader's buffer
MENU_PAGES = (84, 85)                           # the menu in play (G+H) stands there: nothing of the hooks' may
VIEW = slice(16, 144)
CASTLES = 'BDFHJL'
GOLD, STEEL, RED = 0, 64, 128                   # the letters' rows
LETTERS = {4: GOLD, 6: GOLD, 5: STEEL, 7: RED}  # by the game's colour of a text
MENU = {5: GOLD, 3: STEEL, 6: GOLD}             # on the menu the line in cyan is the one that is lit
OUTSIDE = frozenset(scene.OUTSIDE)
SPEED = 0.96                                    # of the original's, at least
PARTS_AT = 2 * rastan.PART_BANK
SAMPLE = 3                                      # states of a recording, and one more for each thing they do not show


# ---- made-up pictures
def level_of(m):
    """The part's tiles by cell, from its place in memory; of a castle its rows from 64 on, as the painted level has them"""
    castle = m[S('local.part.castle')] != 0
    wide, high = (64, 64) if castle else (256, 16)
    a, b = S('local.level.map'), S('local.level.blocks')
    blocks = np.array(list(m[a:a + wide * high])).reshape(high, wide)
    squares = np.array([m[(b + i) & 0xFFFF] for i in range(16 * 256)]).reshape(256, 4, 4)
    tiles = squares[blocks].swapaxes(1, 2).reshape(4 * high, 4 * wide)
    named = blocks.repeat(4, 0).repeat(4, 1) * 16 + np.arange(4 * high)[:, None] % 4 * 4 + np.arange(4 * wide) % 4
    return (tiles[64:], named[64:]) if castle else (tiles, named)


def rgb8(c):
    return [int(round(v * 255 / 7)) for v in (c >> 6 & 7, c >> 3 & 7, c & 7)]


def made_up(folder, letter, m, shown, seed=0, whole=()):
    """The folder with the pictures of one part. shown: {address: (kind, cells wide, cells high)} of the pictures the states show. whole: kinds all of whose
    pictures get a painting"""
    from PIL import Image
    rng = np.random.default_rng(seed + ord(letter))
    colours = [int(c) for c in rng.permutation(512)[:110] if c >> 1 != 0xE3] + [0x1C6]          # not-address: with the one the machine takes for clear
    ground, sky, some = np.array(colours[:50]), np.array(colours[50:90] + colours[-1:]), colours[90:]

    def save(name, dots):
        path = os.path.join(folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        table = np.array([rgb8(c) for c in range(512)] + [[255, 0, 255]], np.uint8)
        Image.fromarray(table[dots]).save(path, compress_level=1)
    tiles, named = level_of(m)
    v, u = np.mgrid[0:8, 0:8]
    for name, by in (('levels', named), ('levels_small', tiles)):
        n = np.unique(by)
        a, b, c, d = (rng.integers(0, k, n.size)[:, None, None] for k in (50, 49, 5, 5))
        cells = ground[(a + (((c + 1) * u + (d + 1) * v) % 7 < 3) * (b + 1)) % 50]
        cells[:, 0, 0] = ground[np.arange(n.size) % 50]
        cells[:, 0, 1] = ground[np.arange(n.size) // 50 % 50]
        dots = cells[np.searchsorted(n, by)]
        dots[tiles < 16] = 512                                                  # the game's own backdrop
        see = (tiles >= 16) & (tiles % 4 == 1)
        dots[see] = np.where((u + v) % 3 == 0, 512, dots[see])
        h, w = tiles.shape
        save('%s/%s.png' % (name, letter), dots.swapaxes(1, 2).reshape(8 * h, 8 * w))
    y, x = np.mgrid[0:304 if letter in CASTLES else 176, 0:512]
    save('backdrops/%s.png' % letter, sky[(x * 7 + y * 13 + x * y // 97 + (x == 0) * 5) % 41])
    # the figures: two of three painted, their dots anywhere in the box, some a dot beyond it; the hero of the screens outside play all painted
    hero = {S('local.picture.hero'): ('hero', 4, 3), S('local.picture.legs'): ('hero', 4, 3), S('local.picture.axe'): ('weapon', 3, 4)}
    figures, places = [], []
    for i, (at, (kind, w, h)) in enumerate(sorted({**shown, **hero}.items())):
        dx, dy = i % 4, i % 6
        size, at_ = (8 * w - dx + (i % 5 == 1), 8 * h - dy), 3 * ((i if kind == scene.TWISTS else KINDS.index(kind)) % 2)       # 13 colours and black; two palettes, so that each kind's one colour has room
        pool = some[at_:at_ + 13]
        v, u = np.mgrid[0:size[1], 0:size[0]]
        k = 1 + (u * (1 + i % 3) + v * 2 + i) % (len(pool) + 1)
        k[(3 * u + 5 * v + i) % 7 < 2] = 0
        figures.append(dict(id=i, kind=kind, wide=size[0], high=size[1], painted=at in hero or kind in whole or kind in WALKERS or i % 3 != 2, colours=['000'] + ['%03o' % c for c in pool],
                            dots=[''.join('.123456789abcdef'[c] for c in row) for row in k.tolist()]))
        places.append(dict(id=i, part=letter, at=at, w=w, dx=dx, dy=dy, seen=1))
    # steps: the enemies that walk, one kind by its place, the next with its legs: four pictures in the box, none like another
    steps = {}
    for f in [f for f in figures if f['painted'] and f['kind'] in WALKERS]:
        four = []
        for k in range(4):
            four.append(1000 + 4 * len(steps) + k)
            figures.append({**f, 'id': four[-1], 'left': -(k % 3), 'dots': [''.join('.' if c == '.' or (u + 2 * v + 3 * k) % 11 == 0 else '123456789abcd'[(int(c, 16) + k) % 13] for u, c in enumerate(row)) for v, row in enumerate(f['dots'])]})
        steps[str(f['id'])] = dict(by=steps_by(f['kind']), of=four)
    swap = {'hero': {letter: [['%03o' % some[1], '%03o' % some[-1]]]}}
    with open(os.path.join(folder, 'figures.json'), 'w') as f:
        json.dump(dict(figures=figures, recolour=swap, steps=steps), f)
    with open(os.path.join(folder, 'places.json'), 'w') as f:
        json.dump(places, f)
    # the panel: colour numbers from PANEL_FROM on, the first of them black
    at = scene.PANEL_FROM
    many = [int(c) for c in rng.permutation(512) if c and c >> 1 != 0xE3]                       # not-address: RRRGGGBB
    table = [0] * (3 * at) + [0, 0, 0] + [v for c in many[:44] for v in rgb8(c)]

    def paint(name, dots):
        im = Image.fromarray(dots.astype(np.uint8), 'P')
        im.putpalette(table)
        os.makedirs(os.path.join(folder, 'panel'), exist_ok=True)
        im.save(os.path.join(folder, 'panel', name + '.png'), compress_level=1)
    y, x = np.mgrid[0:192, 0:256]
    dots = at + 1 + (x // 8 * 5 + y // 8 * 3 + (x % 16 == y % 16) * 11) % 43
    for lines, columns in ((slice(0, 16), slice(48, 104)), (slice(0, 16), slice(136, 192)), (slice(176, 184), slice(56, 192))):
        dots[lines, columns] = at + 1 + (x % 8 * 3 + y * 5)[lines, columns] % 43            # the same under each digit and each cell of the bar
    paint('panel', dots)
    names = {'heart at rest': (0, 0, 40, 32), 'heart beating': (40, 0, 40, 32), 'digits score': (0, 80, 80, 16), 'digits high score': (80, 80, 80, 16), 'digits round and lives': (160, 80, 80, 16)}
    names.update({n: (32 * i, 32, 32, 32) for i, n in enumerate(scene.ITEMS)})
    names.update({n: (8 * i, 64, 8, 8) for i, n in enumerate(('red first', 'red middle', 'red last', 'yellow middle', 'yellow last', 'empty first', 'empty middle', 'empty last'))})
    dots = at + 1 + (x * 11 + y * 17 + x * y // 13) % 43
    dots[(x * 3 + y) % 5 == 0] = 0
    outer = (y >= 32) & (y < 64) & ((x % 32 < 8) | (x % 32 >= 24))
    dots[outer] = 0
    paint('parts', dots)
    with open(os.path.join(folder, 'panel', 'parts.json'), 'w') as f:
        json.dump(dict(parts={n: dict(zip('xywh', q)) for n, q in names.items()}), f)
    y, x = np.mgrid[0:48, 0:256]
    dots = at + 1 + (x // 8 * 7 + y // 8 * 5 + x * 3 + y * 2) % 43
    dots[(x + 2 * y) % 4 == 0] = 0
    paint('letters', dots)
    # the pages outside play, each with colours of its own, and the plate of GAME OVER, with most of its own too
    y, x = np.mgrid[0:192, 0:256]
    for i, name in enumerate(scene.OUTSIDE):
        some = np.array([int(c) for c in rng.permutation(512) if c >> 1 != 0xE3][:190 - 20 * i])                      # not-address: RRRGGGBB
        save('pages/%s.png' % name, some[(x * (3 + i) + y * 7 + x * y // 61 + (x % 32 == y % 32) * 5) % len(some)])
    save('pages/gameover.png', np.array(many[41:56])[(x * 3 + y * 5)[:16, :96] % 15])


WALKERS = 'beast', 'four arms', 'soldier', 'horned', 'lizard', 'shield', 'wizard'         # enemies whose painting can have four steps


def steps_by(kind):
    """How a made-up walker's step is chosen"""
    return scene.STEPS_BY[WALKERS.index(kind) % 2]


# ---- what has to be seen
class Seen(object):
    """From the folder's pictures and the original's own memory alone. A picture: 192 rows of 256 colours of 9 bits, -1 nothing"""

    def __init__(self, folder, letter, small):
        self.letter, self.castle = letter, letter in CASTLES
        take = lambda name: self.two(scene.picture(os.path.join(folder, name)))
        self.level, self.back = take('%s/%s.png' % ('levels_small' if small else 'levels', letter)), take('backdrops/%s.png' % letter)
        self.stone = self.two(scene.stone_of(scene.picture(os.path.join(folder, 'levels_small' if small else 'levels', letter + '.png')), letter))
        self.data, self.figs, self.uses = scene.pictures_of(folder, letter)
        self.own = scene.own_colours(letter)
        self.steps = self.data.get('steps', {}) if scene.with_steps(folder, letter, scene.KIND_SMALL if small else scene.KIND_FINE, self.own) else {}
        self.framed = True                                                      # False: the pack has no panel: the game's own is seen
        read = lambda name: np.array(scene.panel_picture(folder, name))
        colour = np.array(scene.panel_picture(folder, 'panel').getpalette()).reshape(-1, 3)
        colour = np.vstack([colour, np.zeros((256 - len(colour), 3), int)])
        colour = self.two(scene.rgb333(colour))
        self.panel, self.parts, self.letters = (np.where(q == 0, -1, colour[q]) for q in (read('panel'), read('parts'), read('letters')))
        with open(os.path.join(folder, 'panel', 'parts.json')) as f:
            self.names = json.load(f)['parts']
        self.digits, self.hearts = {}, {}
        self.pages = {n: take('pages/%s.png' % n) for n in scene.OUTSIDE}
        self.plate = take('pages/gameover.png')

    @staticmethod
    def two(a):
        """The machine's one clear colour is a shade off in the pack"""
        return np.where(a >> 1 == 0xE3, a - 2, a)               # not-address: RRRGGGBB

    def view(self, m, c):
        """The scenery: the level over the backdrop, which moves a dot a cell, the stones and the ropes. A cell that is none of these is a fault of the check's"""
        word = lambda a: m[a] | m[a + 1] << 8
        x = m[S('local.var.view.x')] | m[S('local.var.view.x') + 1] << 2
        y = (m[S('local.var.view.y')] | m[S('local.var.view.y') + 1] << 2) - (64 if self.castle else 0)
        level = self.level[8 * y:8 * y + 128, 8 * x:8 * x + 256]
        back = self.back[np.minimum(y + np.arange(128), len(self.back) - 1)][:, (x + np.arange(256)) % 512]
        out = np.where(level < 0, back, level)
        ring, at, stone = S('local.ring'), word(S('local.var.ring')), S('local.stone.cells')
        cell = S('local.level.cells')
        ropes = set()
        for j in range(3):
            a = S('local.rope.records') + 0x72 * j
            for b in range(a, a + 108, 9) if m[a - 6] & 1 else ():
                if m[b] & 1:
                    v, u = 8 * m[b + 2] + 4 * (m[b + 4] & 1), 8 * m[b + 1] + 4 * (m[b + 3] & 1)
                    ropes.add((v, u))
        tiles = level_of(m)[0][y:y + 16, x:x + 32]
        for k in range(512):
            q, (row, col) = word(ring | (at + 2 * k) & 0x3FF), (k >> 5, k & 31)
            if stone <= q < stone + 144:
                i = (q - stone) // 9
                out[8 * row:8 * row + 8, 8 * col:8 * col + 8] = self.stone[8 * (i // 4):8 * (i // 4) + 8, 8 * (i % 4):8 * (i % 4) + 8]
                c['cells of a stone'] += 1
            elif q != (cell + 9 * int(tiles[row, col])) & 0xFFFF:
                c['a cell of the game\'s that is not the level\'s!'] += 1
        rope = [r << 6 | g << 3 | b for r, g, b in scene.ROPE]
        for v, u in ropes:
            for dy in range(4):
                for dx in range(4):
                    if v + dy < 128 and u + dx < 256:
                        out[v + dy, u + dx] = rope[(0, 0, 1, 2)[(dx + dy) % 4]]
        c['pieces of rope'] += len(ropes)
        return out

    def put(self, out, name, x, y, dx=0, w=None):
        q = self.names[name]
        w = w or q['w']
        a, to = self.parts[q['y']:q['y'] + q['h'], q['x'] + dx:q['x'] + dx + w], out[y:y + q['h'], x:x + w]
        to[a >= 0] = a[a >= 0]

    def panel_of(self, m, c):
        """The panel, by the game's values; and its own panel on the screen has to say the same"""
        out = self.panel.copy()
        if not self.framed:
            return np.full((192, 256), -1)
        dots = lambda x, y, w, h: bytes(m[(hwaddr.SCREEN | (v & 0xC0) << 5 | (v & 7) << 8 | (v & 0x38) << 2 | x >> 3) + i] for v in range(y, y + h) for i in range(w // 8))
        score = S('local.var.score')
        digits = [('digits score', 48 + 8 * i, 0, m[score + i]) for i in range(7)] + [('digits high score', 136 + 8 * i, 0, m[score + 7 + i]) for i in range(7)]
        for name, x, y, v in digits + [('digits round and lives', 248, 0, m[S('local.part.castle') + 1]), ('digits round and lives', 224, 168, m[S('local.var.lives')])]:
            if self.digits.setdefault(dots(x, y, 8, 16), v) != v:
                c['the original shows another digit!'] += 1
            self.put(out, name, x, y, 8 * v, 8)
        v = m[S('local.panel.heart')]
        if self.hearts.setdefault(dots(8, 152, 40, 32), v) != v:
            c['the original shows another heart!'] += 1
        self.put(out, ('heart at rest', 'heart beating')[v], 8, 152)
        for i, name in enumerate(scene.ITEMS):
            lit = any(m[hwaddr.ATTR + 32 * (18 + v) + 7 + 3 * i + u] & 7 and any(dots(56 + 24 * i + 8 * u, 144 + 8 * v, 8, 8)) for v in range(4) for u in range(2))
            if lit:
                self.put(out, name, 48 + 24 * i, 144)
                c['things in the panel'] += 1
        for i in range(17):
            paper, end = m[hwaddr.ATTR + 32 * 22 + 7 + i] >> 3 & 7, 0 if i == 0 else 2 if i == 16 else 1
            red = 0 if i == 0 else 2 if i == 6 else 1
            name = {2: ('red first', 'red middle', 'red last')[red], 6: (None, 'yellow middle', 'yellow last')[end], 0: ('empty first', 'empty middle', 'empty last')[end]}.get(paper)
            c['cells of the bar lost'] += paper == 0
            self.put(out, name, 56 + 8 * i, 176)
        return out

    def painted(self, out, use, left, top, w, turned, rows):
        i, dx, dy = use
        q = self.figs[i]
        dx += q.get('left', 0)                                                  # a step may reach out of the figure's own box
        swap = dict(map(tuple, self.data['recolour'].get(q['kind'], {}).get(self.letter, ())))
        colour = [int(self.two(np.array(int(swap.get(k, k), 8)))) for k in q['colours']]
        for v, row in enumerate(q['dots']):
            for u, k in enumerate(row):
                if k != '.':
                    x, y = 8 * left + (8 * w - 1 - dx - u if turned else dx + u), 8 * top + 16 + dy + v
                    if 0 <= x < 256 and rows[0] <= y < rows[1]:
                        out[y, x] = colour[int(k, 16) - 1]

    def plain(self, out, objects, figures, kind):
        q = rastan.Figures.__new__(rastan.Figures)
        q.look, q.objects, q.figures = None, objects, figures
        for y, line in q.picture().items():
            for x, v in enumerate(line):
                if v:
                    out[y, x] = 0 if v & 15 == 1 else self.two(np.array(self.own[KINDS[kind]]))

    def figures(self, f, c, over=False):
        """The sprites, in the order the original draws them: a later one covers. over: at GAME OVER, without its cells"""
        out = np.full((192, 256), -1)
        columns, lines = rastan.TEXT
        for q, at in zip(f.objects, f.where):
            kind, x, y = q[:3]
            if at in self.uses:
                self.painted(out, self.uses[at], x, y, 1, 0, (16, 144))
                c['painted figures'] += 1
            elif not (over and columns[0] - 1 <= x <= columns[-1] + 1 and lines[0] - 1 <= y <= lines[-1] + 1):
                self.plain(out, [q], [], kind)
                c['figures without a painting'] += 1
        for q, step in zip(f.figures, f.steps):
            kind, left, top, w, _, turned, _, at, _ = q
            if at in self.uses:
                use = self.uses[at]
                four = self.steps.get(str(use[0]))
                if four:                                                        # the picture of its step, in the same place
                    use = (four['of'][step[four['by']]], *use[1:])
                    c['steps by its %s, %d' % (four['by'], step[four['by']])] += 1
                self.painted(out, use, left, top, w, turned, (16, 144))
                c['painted figures'] += 1
            else:
                self.plain(out, [], [q], kind)
                c['figures without a painting'] += 1
        if over:
            out[16 + 8 * lines[0]:24 + 8 * lines[-1], 8 * columns[0]:8 * columns[-1] + 8] = -1
        return out

    def text(self, out, m, at, colours=LETTERS):
        """A list of the game's texts in the painted letters: 8 lines, the middle of the game's 16"""
        while m[at] and self.framed:
            row, to = colours[m[at]], m[at + 1] | m[at + 2] << 8
            x, y, at, last = 8 * (to & 31), 4 + 8 * (to >> 5 & 7) + 8 * (to >> 8 & 0x18), at + 3, 0
            while not last:
                k, last = m[at] & 127, m[at] & 128
                at += 1
                if k != 32:
                    n = row + (k if k < 10 else k - 48 if k < 58 else k - 55)    # the game has its digits as 0 to 9
                    a = self.letters[8 * (n // 32):8 * (n // 32) + 8, 8 * (n % 32):8 * (n % 32) + 8]
                    to = out[y:y + 8, x:x + 8]
                    to[a >= 0] = a[a >= 0]
                x += 8
        return out


class Figures(rastan.Figures):
    """With the addresses of the small objects' pictures"""

    def __init__(self, sim):
        rastan.Figures.__init__(self, sim)
        self.where, self.steps = [], []

    def figure(self):
        r, m = self.sim.registers, self.sim.memory
        iy = r[10] << 8 | r[11]
        x = m[iy + 5]                                                           # in half cells
        if rastan.Figures.figure(self):
            self.steps.append({'place': (4 - x if m[iy] & 2 else x) % 4, 'legs': m[iy + 33 + 14] % 4, 'own': m[iy + 14] % 4})      # the record behind it counts the legs' steps
            return True
        return False

    def object(self):
        r, m = self.sim.registers, self.sim.memory
        at = m[r[12]] | m[(r[12] + 1) & 0xFFFF] << 8
        if rastan.Figures.object(self):
            self.where.append(at)
            return True
        return False


# ---- the machine
class Next(rastan.Next):
    """The Next with all its slots, Layer 2 with its own palette, a card, and no page above the last of a 1 MB one if it is one"""
    OWN = {0: ROM, 1: rastan.HOOK_PAGE, 2: 10, 3: 11, 4: 4, 5: 5, 6: 0, 7: 1}
    esx = nxbreader.Machine.esx

    def __init__(self, sim, pages, card, big):
        rastan.Next.__init__(self, sim, pages)
        self.slots, self.pals, self.l2_window, self.l2_at = dict(self.OWN), {}, [0, 255, 0, 191], 0
        self.card, self.big, self.watching = card, big, False
        self.files, self.calls, self.bad, self.m, self.R = {}, [], [], sim.memory, sim.registers
        self.lit, self.dark = [], 0                                             # the pictures Layer 2 went on with, and how often it went off
        for slot, page in self.OWN.items():
            self.nr[0x50 + slot] = page
        self.nr[0x0A], self.nr[0x8C] = 1, 0x80

    def key(self, page, slot):
        return (ROM, slot) if page == ROM else page

    def absent(self, page):
        return isinstance(page, int) and page >= SMALL_NEXT and not self.big

    def lose(self):
        """What was written to a page this Next does not have"""
        for slot, page in self.slots.items():
            if page != ROM and self.absent(page):
                self.m[8192 * slot:8192 * slot + 8192] = [255] * 8192

    def page(self, p):
        for slot, q in self.slots.items():
            if q == p:
                return self.m[8192 * slot:8192 * slot + 8192]
        return self.pages[p]

    def nextreg(self, reg, v):
        if 0x50 <= reg <= 0x57:
            slot = reg - 0x50
            old, at, m = self.key(self.slots[slot], slot), 8192 * slot, self.m
            new = self.key(v, slot)
            if new != old:
                now = m[at:at + 8192]
                other = [s for s, q in self.slots.items() if s != slot and self.key(q, s) == old]
                if other and now != m[8192 * other[0]:8192 * other[0] + 8192]:
                    self.c['a page written while it is in two slots!'] += 1
                if old == (ROM, slot) and now != self.pages.setdefault(old, now):
                    self.c['the ROM written!'] += 1
                if not self.absent(old):
                    self.pages[old] = now
                other = [s for s, q in self.slots.items() if s != slot and self.key(q, s) == new]
                if other:
                    now = m[8192 * other[0]:8192 * other[0] + 8192]
                elif self.absent(new):
                    now = [255] * 8192
                else:
                    if new not in self.pages:
                        self.c['a page never filled: %s!' % (new,)] += 1
                    now = self.pages.get(new, [0] * 8192)
                m[at:at + 8192] = now
                self.slots[slot] = v
            hooklib.NextModel.nextreg(self, reg, v)
            return
        if reg in (0x12, 0x17, 0x38):
            self.beam()
        if reg == 0x43:
            self.palette = self.pals.setdefault(v >> 4 & 7, {})
        elif reg == 0x1C and v & 1:
            self.l2_at = 0
        elif reg == 0x18:
            self.l2_window[self.l2_at], self.l2_at = v, (self.l2_at + 1) & 3
        was = self.nr.get(0x69, 0) & 0x80
        rastan.Next.nextreg(self, reg, v)
        if reg == 0x69:
            self.dark += bool(was and not v & 0x80)
            if v & 0x80 and not was:
                self.lit.append(self.layer2())

    def _attr(self, n, k, v):
        self.beam()
        rastan.Next._attr(self, n, k, v)

    def beam(self):
        """The picture must not change while the beam is in the view, lines 16 to 143; sprites are made a line ahead"""
        if self.watching and 14 <= self.line() < 144:
            self.c['changed with the beam in the view!'] += 1

    def layer2(self):
        """192 rows of 256 colours, -1 where it is clear or off"""
        out = np.full((192, 256), -1)
        if not self.nr.get(0x69, 0) & 0x80:
            return out
        if self.nr.get(0x70, 0):
            raise ValueError('Layer 2 is not 256 by 192')
        dots = np.array([v for k in range(6) for v in self.page(2 * self.nr[0x12] + k)]).reshape(192, 256)
        pal = self.pals.get(1, {})
        colour = np.array([-1 if pal.get(i, 0) >> 1 == 0xE3 else pal.get(i, 0) for i in range(256)])       # not-address: the clear one
        x0, x1, y0, y1 = self.l2_window
        out[y0:y1 + 1, x0:x1 + 1] = colour[np.roll(dots, -self.nr.get(0x17, 0), 0)][y0:y1 + 1, x0:x1 + 1]
        return out

    def picture(self):
        """A sprite with a higher number covers, unless bit 6 of NextREG 0x15 turns it round"""
        if not self.nr.get(0x15, 0) & 0x40:
            return rastan.Next.picture(self)
        self.attrs = self.attrs[::-1]
        try:
            return rastan.Next.picture(self)
        finally:
            self.attrs = self.attrs[::-1]

    def sprites(self):
        if self.nr.get(0x15, 0) & 0x1D != 1:
            self.c['the sprites are not on and in front of Layer 2!'] += 1
        out, pal = np.full((192, 256), -1), self.pals.get(2, {})
        for y, line in self.picture().items():
            for x, v in enumerate(line):
                if v:
                    out[y, x] = pal.get(v, 0)
        return out


def patched(on=True, colours=True):
    q = rastan.Patch(['Painted scenery'] if on else [], pack_path=CARD)
    if not colours:
        q.code[q.syms['opt_colour'] - 0x2000] = 0
    return q


class Build(object):
    """The painted build, from its first clear of the screen on: it reads the pack from the card by its own code. Then a part, as the game loads it"""

    def __init__(self, patch, first, letter, card, big):
        self.patch, y = patch, patch.syms
        sim = rastan.machine(rastan.image(patch, first, patch.code), patched=True)
        pages = rastan.colour_page(patch)
        pages[rastan.READER_PAGE] = list(patch.extra_banks[rastan.READER_PAGE // 2][:8192])
        rng = random.Random(1)
        for p in range(BIG_NEXT if big else SMALL_NEXT):                             # what is in the others must not matter, and must not change where it is not the hooks'
            if p not in pages and p not in (0, 1, 4, 5, 10, 11, rastan.HOOK_PAGE):
                pages[p] = [rng.randrange(256)] * 8192
        pages[ROM, 1] = [0] * 8192
        self.own = first[BASE:BASE + PART]
        for k in range(rastan.PARTS):
            d = list(self.own) + [0x77] * (2 * 8192 - PART)
            pages[PARTS_AT + 2 * k], pages[PARTS_AT + 2 * k + 1] = d[:8192], d[8192:]
        self.n = n = Next(sim, pages, card, big)
        self.was = {p: list(d) for p, d in pages.items()}
        at = patch.syms['reader_org'] + bytes(pages[rastan.READER_PAGE]).index(PROBE)
        self.c, esx = Counter(), {8: self.esx, at + 2: n.lose, at + 5: n.lose}
        self.reads, self.titles = esx, []
        sim.memory[S('local.var.part')] = 0                                     # the title, before any part; then the part is loaded behind it
        sim.registers[26] = 0
        for start, end in ((S('local.next.part'), S('local.next.part') + 3), (S('local.load.call'), S('local.load.back'))):
            sim.registers[12], sim.registers[24] = SP0, start
            go(sim, (end,), esx, limit=60000000)
            sim.memory[S('local.var.part')] = ord(letter)
            self.titles.append((n.layer2(), n.sprites(), bytes(sim.memory[hwaddr.SCREEN:hwaddr.PRINTER_BUFFER])))
        self.dark, self.lit = n.dark, list(n.lit)
        sim.memory[y['v_go']] = 1                                               # play begins
        sim.registers[12], sim.registers[24] = SP0, S('local.part.end') + 8
        go(sim, (S('local.part.end') + 11,), esx, limit=60000000)
        self.sim, self.sound = sim, True
        if {k: v for k, v in n.slots.items()} != Next.OWN or n.nr[7] & 3:
            self.c['loading: pages or speed left!'] += 1
        if n.bad:
            self.c['loading: %s!' % n.bad[0]] += 1
        self.free(n, self.c)
        self.c.update({'loading: ' + k: v for k, v in n.c.items() if k.endswith('!')})
        n.c.clear()
        self.painted = sim.memory[y['v_paint']]
        self.hooks, self.base = list(sim.memory[0x2000:hwaddr.SCREEN]), dict(n.pages)

    def esx(self, n=None):
        n = n or self.n
        if not n.nr[0x0A] & 0x10:
            return
        part = lambda k: n.m[8192 * k:8192 * k + 8192]
        twice = [(a, b) for a in n.slots for b in n.slots if a != b and n.key(n.slots[a], a) == n.key(n.slots[b], b)]
        was = {a: part(a) for a, _ in twice}
        n.esx()
        for a, b in twice:                                                      # a page at two slots: what the card wrote through one is seen through the other
            if part(a) != was[a]:
                n.m[8192 * b:8192 * b + 8192] = part(a)

    def free(self, n, c):
        """Nothing outside the hooks' own pages has changed: not the parts, not the menu's bank, none that is not told of"""
        own = set(LAYER2) | {rastan.HOOK_PAGE, rastan.COLOUR_PAGE, rastan.READER_PAGE, 0, 1, 4, 5, 10, 11}
        own |= set(range(SMALL_NEXT, SMALL_NEXT + 96)) | {SMALL_NEXT + 100} if n.big else set(SMALL_PAGES)
        for p, d in self.was.items():
            if isinstance(p, int) and p not in own:
                now, end = n.page(p), 8192
                if PARTS_AT <= p < PARTS_AT + 2 * rastan.PARTS and p & 1:
                    end = PART - 8192                                           # behind a part the panel's pictures are kept
                if now[:end] != d[:end]:
                    c['the menu in play is written over!' if p in MENU_PAGES else 'a page that is not the hooks\' is written: %d!' % p] += 1

    def at(self, memory, registers):
        """-> the machine in a recorded state"""
        p = rastan.machine(rastan.image(self.patch, memory, self.hooks), registers, patched=True)
        n = Next(p, dict(self.base), self.n.card, self.n.big)
        n.pals = {k: dict(v) for k, v in self.n.pals.items()}
        n.l2_window, n.window = list(self.n.l2_window), list(self.n.window)
        for k in (0x12, 0x14, 0x15, 0x16, 0x17, 0x4B, 0x69, 0x70, 0x71):
            if k in self.n.nr:
                n.nr[k] = self.n.nr[k]
        p.memory[self.patch.syms['v_panel']] = 1
        return p, n


# ---- the checks
def differ(c, name, got, want):
    bad = int((got != want).sum())
    if bad:
        c['%s!' % name] += 1
        c['%s: dots off' % name] += bad


def updates(build, seen, memory, registers, c, times=3, more=True):
    """A recorded state on for some updates, in the original and in the painted build side by side; then the end of play, with GAME OVER"""
    o, (p, n), patch = rastan.machine(memory, registers), build.at(memory, registers), build.patch
    n.watching, dice = True, rastan.chances(memory)
    sites = {x + i for x, _, new in patch.sites for i in range(len(new))}
    for u in range(times):
        chance, t = [], Counter()
        note, f, start = {a: lambda: chance.append(o.registers[15]) for a in dice}, Figures(o), o.registers[25]
        go(o, (COPIED,), {**note, **f.at})
        go(o, (DONE,), note)
        t['original'], draw, start = o.registers[25] - start, iter(chance), n.now()
        given = {a: lambda: p.registers.__setitem__(15, next(draw, 0)) for a in dice}
        go(p, (COPIED,), given, limit=9000000)
        go(p, (DONE,), given)
        c['T painted'] += round(n.now() - start)
        c['T original beside it'] += t['original']
        c['painted updates'] += 1
        m, shown = o.memory, n.layer2()
        view, panel = seen.view(m, c), seen.panel_of(m, c)
        differ(c, 'painted view', shown[VIEW], view)
        differ(c, 'painted panel', np.delete(shown, VIEW, 0), np.delete(panel, VIEW, 0))
        differ(c, 'painted figures', n.sprites(), seen.figures(f, c))
        c.update({k: v for k, v in n.c.items() if k.endswith('!')})
        n.c.clear()
        if u + 1 == times and more:
            over(build, seen, o, p, n, f, view, panel, c)
        chance.clear()
        go(o, (TOP,) + ENDS, note)
        draw = iter(chance)
        given = {a: lambda: p.registers.__setitem__(15, next(draw, 0)) for a in dice}
        go(p, (TOP,) + ENDS, given, limit=9000000)
        a, b = o.memory, p.memory
        if o.registers[24] != p.registers[24]:
            c['painted: goes on elsewhere!'] += 1
        bad = [i for i in range(hwaddr.PRINTER_BUFFER, rastan.STACK) if a[i] != b[i] and i not in rastan.SCRATCH and i not in sites] if a[hwaddr.PRINTER_BUFFER:] != b[hwaddr.PRINTER_BUFFER:] else ()
        if bad:
            c['painted: memory %04X!' % bad[0]] += len(bad)
        if any(o.registers[i] != p.registers[i] for i in rastan.CMP if i not in rastan.SPENT):
            c['painted: registers!'] += 1
        if n.slots != Next.OWN or n.nr[7] & 3:
            c['painted: pages or speed left!'] += 1
        if o.registers[24] != TOP or p.registers[24] != TOP:
            break
    build.free(n, c)


def over(build, seen, o, p, n, f, view, panel, c):
    """GAME OVER now: its plate in the picture on show, no sprite in its cells; the machine is as before afterwards"""
    keep = list(p.registers), list(p.memory), [list(a) for a in n.attrs], bytes(n.pattern), {k: list(v) for k, v in n.pages.items()}, dict(n.nr), n.watching
    n.watching = False
    p.registers[12], p.registers[24] = SP0, S('local.over.text')
    go(p, (S('local.over.text') + 3,), limit=9000000)
    want = panel.copy()
    want[VIEW] = view
    columns, rows = rastan.TEXT
    want[16 + 8 * rows[0]:24 + 8 * rows[-1], 8 * columns[0]:8 * columns[-1] + 8] = seen.plate if seen.framed else -1       # without it the game's own text is seen there
    differ(c, 'painted GAME OVER', n.layer2(), want)
    differ(c, 'painted figures at GAME OVER', n.sprites(), seen.figures(f, Counter(), over=True))
    c['painted ends of play'] += 1
    p.registers[:], p.memory[:] = keep[0], keep[1]
    n.attrs[:], n.pattern[:], n.halves, n.pages, n.nr, n.watching = keep[2], keep[3], None, keep[4], keep[5], keep[6]
    n.slots = dict(Next.OWN)


def less(a, k):
    """A picture k steps of the fade on"""
    return np.where(a < 0, a, np.maximum((a >> 6 & 7) - k, 0) << 6 | np.maximum((a >> 3 & 7) - k, 0) << 3 | np.maximum((a & 7) - k, 0))


def walk(build, memory, registers, lose=False):
    """From a recorded state by the game's own code: the end of play, a castle done, the title, the part loaded again, the menu with each line lit, play begins and
    ends, the last castle done, the credits, the title. -> [(name, step of a fade or None, Layer 2, sprites, the game's own screen)], the machine. lose: the card is
    taken out before the credits"""
    p, n = build.at(memory, registers)
    m, r, y, out = p.memory, p.registers, build.patch.syms, []
    n.card = dict(n.card)
    n.files, reads = {k: list(v) for k, v in build.n.files.items()}, {8: lambda: build.esx(n)}
    done, over, title, menu, fade = (S('local.' + k) for k in ('castle.done', 'play.end', 'next.part', 'menu.entry', 'fade'))

    def run(start, end, at=None):
        r[12], r[24] = SP0, start
        go(p, (end,), {**reads, **(at or {})}, limit=60000000)

    def see(name, step=None):
        out.append((name, step, n.layer2(), n.sprites(), bytes(m[hwaddr.SCREEN:hwaddr.PRINTER_BUFFER])))

    def fades(name, start, end):
        steps = []
        run(start, end, {fade + 8: lambda: (steps.append(0), see(name, len(steps)))})
    go(p, (DONE,), limit=9000000)
    r[26] = 0
    see('play')
    fades('play', S('local.part.end') + 5, S('local.part.end') + 8)
    castle, m[y['v_go']] = S('local.part.castle'), 0
    m[S('local.menu.tune')] = 0
    m[castle:castle + 2] = [1, 2]
    n.lit, n.dark = [], 0
    run(S('local.part.end') + 8, done)
    run(done, over)
    see('castle')
    fades('castle', over + 3, title)
    run(title, title + 3)
    see('title')
    own, dark = m[BASE:BASE + PART], n.dark
    run(S('local.load.call'), S('local.load.back'))
    m[BASE:BASE + PART], m[castle:castle + 2] = own, memory[castle:castle + 2]
    see('title')
    for k in (None, 1, 2, 0):                                                   # the menu comes; then its keys 2, 3, 1
        if k is None:
            run(menu, S('local.menu.start') + 5)
        else:
            r[3] = k
            run(S('local.menu.line'), S('local.menu.start') + 5)
        see('menu')
    if n.dark != dark:
        out.append(('dark', None, None, None, None))
    fades('menu', S('local.menu.start') + 11, S('local.menu.start') + 14)
    m[y['v_go']] = 1
    run(S('local.part.end') + 8, S('local.part.end') + 11)                      # the clear before play
    see('start')
    m[castle:castle + 2] = [1, 6]
    run(S('local.part.end') + 8, done)
    run(done, done + 16)
    see('quest')
    n.lit, lit = [], n.lit
    fades('quest', done + 19, done + 34)
    if lose:
        n.files.clear()
        n.card.clear()
    run(done + 34, done + 43)
    see('credits')
    n.lit += lit
    fades('credits', over + 3, title)
    run(title, title + 3)
    see('title')
    m[castle:castle + 2] = memory[castle:castle + 2]
    return out, p, n


def screens(build, seen, memory, registers, c, pages=OUTSIDE, part=True, plain=None, lose=False):
    """Outside play: each page that is there is its picture, with the menu's lines and the texts of the end in painted letters, no sprite, the fades, and it is not on
    show before it is whole; the title stays while a part is read. pages: those that are there; part: this part is painted. Any other is as `plain` has it: the
    same way with a build without the line"""
    got, p, n = walk(build, memory, registers, lose)
    beside = walk(plain, memory, registers)[0] if plain else None
    names = {'menu': 'title', 'quest': 'end', 'credits': 'end'}
    here, base = {}, {}
    for i, (name, step, layer, sprites, screen) in enumerate(got):
        if name == 'dark':
            c['the title goes off while a part is read!'] += 1
            continue
        there = names.get(name, name) in pages and not (lose and name in ('credits', 'title') and i > len(got) // 2)
        where = 'the page %s%s' % (name, '' if step is None else ' in its fade')
        if name in ('play', 'start') and not part or name not in ('play', 'start') and not there:
            if plain:
                _, _, layer2, sprites2, screen2 = beside[i]
                if (layer >= 0).any() or (layer2 >= 0).any() or (sprites != sprites2).any():
                    c['%s: not as without the line!' % where] += 1
                c['pages like the plain build\'s'] += 1
        elif name == 'play':                                                    # `updates` has looked at the picture itself
            if step is None:
                base[name] = layer, sprites
            differ(c, where, layer, less(base[name][0], step or 0))
            differ(c, where + ', the figures', sprites, less(base[name][1], step or 0))
        elif name == 'start':
            want = seen.panel_of(started(memory), Counter())
            want[VIEW] = 0 if seen.framed else -1
            differ(c, 'the painted panel as play starts', layer, want)
            differ(c, 'no figures as play starts', sprites, np.full((192, 256), -1))
        else:
            if step is None:
                picture, m = seen.pages[names.get(name, name)], bytearray(memory)
                if name == 'menu':
                    lit = here['menu'] = here.get('menu', -1) + 1
                    lines = [S('local.text.menu') + 13 * k for k in range(3)]
                    if lit:
                        for k, at in enumerate(lines):
                            m[at] = 5 if k == (None, 1, 2, 0)[lit] else 3
                    here['lines'] = [m[at] for at in lines]
                    want = seen.text(picture.copy(), m, S('local.text.menu'), MENU)
                else:
                    want = seen.text(picture.copy(), m, S('local.text.' + name)) if name in ('quest', 'credits') else picture
                base[name] = want, picture
            want, picture = base[name]
            if name == 'quest' and step:                                        # the upper half: the letters go, the picture stays
                over = seen.text(np.full((192, 256), -1), memory, S('local.text.quest'))
                want = np.where(over >= 0, less(over, step), picture)
            else:
                want = less(want, step or 0)
            differ(c, where, layer, want)
            differ(c, where + ', no sprites', sprites, np.full((192, 256), -1))
            c['painted pages'] += step is None
            c['steps of a painted fade'] += step is not None
        if beside and beside[i][4] != screen and name != 'play':                # in painted play the game's own is not drawn
            c['%s: the game\'s own screen behind it!' % where] += 1
    whole = [seen.pages[k] for k in ('castle', 'title')] + [seen.text(seen.pages['end'].copy(), memory, S('local.text.quest')), seen.pages['title']] if pages == OUTSIDE and part and not lose else []
    lit = [q for q in n.lit if not any((q == w).all() for w in whole)]
    if whole and len(lit) != 1:                                                 # the one is the panel as play starts
        c['a page is shown before it is whole!'] += 1
    if n.slots != Next.OWN or n.nr[7] & 3:
        c['outside play: pages or speed left!'] += 1
    c.update({'outside play: ' + k: v for k, v in n.c.items() if k.endswith('!')})
    build.free(n, c)


def started(memory):
    """The game's screen with a full bar: every part begins with it"""
    m = bytearray(memory)
    for i in range(17):
        m[hwaddr.ATTR + 32 * 22 + 7 + i] = (2 if i < 7 else 6) << 3
    return m


def shown_by(states):
    """{address: (kind, cells wide, cells high)} of every picture the states show in their next updates"""
    out = {}
    for memory, registers in states:
        o = rastan.machine(memory, registers)
        for u in range(3):
            f = Figures(o)
            go(o, (COPIED,), f.at)
            out.update({at: (KINDS[q[0]], 1, 1) for q, at in zip(f.objects, f.where)})
            out.update({q[7]: (KINDS[q[0]], q[3], q[4]) for q in f.figures})
            go(o, (TOP,) + ENDS)
            if o.registers[24] != TOP:
                break
    return out


class Pack(object):
    """The pack of one part, the panel and the pages outside play"""

    def __init__(self, folder, letter, kinds=(scene.KIND_SMALL, scene.KIND_FINE)):
        data, _ = scene.make(folder, scene.own_colours, letter, kinds, log=lambda s: None)
        self.letter, self.rows = letter, {x[0]: data[x[1]:x[1] + x[2]] for x in nxb.table(data)}

    @staticmethod
    def part(k):
        return chr(65 + ((k & 0xFFFF) >> 4))                    # not-address: 16 bits

    def data(self, leave=lambda part, kind: False, fits=scene.FITS, rows=None):
        rows = {k: v for k, v in (rows or self.rows).items() if not leave(self.part(k), k >> 16)}
        made = [dict(key=k, kind=k >> 16, number=k & 0xFFFF, what='') for k in rows]          # not-address: 16 bits
        out = nxb.build(scene.SYSTEM, scene.GAME_ID, fits, scene.CODEC, rows, made)
        return out[0] if isinstance(out, tuple) else out

    def long(self, name):
        """The page is right but for its length: over 32K, with bytes nobody needs behind each stream"""
        rows, k = dict(self.rows), nxb.key(scene.KIND_SMALL, 16 * scene.PAGES_PART + scene.OUTSIDE.index(name))
        e, at, head, body = rows[k], 16 + 512, bytearray(rows[k][:4]), b''
        for i in range(6):
            n = e[4 + 2 * i] | e[5 + 2 * i] << 8
            s = e[at:at + n]
            at += n
            s = s.ljust(min(2 * scene.PAGE - (528 + len(body)) % scene.PAGE, max(n, 6000)), b'\0')
            head += len(s).to_bytes(2, 'little')
            body += s
        rows[k] = bytes(head) + e[16:528] + body
        if len(rows[k]) <= scene.LONGEST:
            raise ValueError('the page is not long')
        return Pack.data(self, rows=rows)

    def damaged(self, bad=None):
        """One bit is wrong in the part's own entries, or in the page `bad`"""
        data = bytearray(self.data())
        for k, at, n, _ in nxb.table(bytes(data)):
            if self.part(k) == self.letter if bad is None else k == nxb.key(scene.KIND_SMALL, 16 * scene.PAGES_PART + scene.OUTSIDE.index(bad)):
                data[at + n // 2] ^= 4
        return bytes(data)


def folder_of(t, folder, letter, states):
    """The paintings' folder, or t with made-up pictures for these states"""
    if folder:
        return folder
    shown = shown_by(states)
    made_up(t, letter, states[0][0], shown)
    own = scene.own_colours(letter)
    palettes, _, kinds, _ = scene.palettes_of(*scene.pictures_of(t, letter), letter, own)
    whole = scene.off_colour(palettes, kinds, own)
    if whole:                                                                   # some rounds have more different colours than there are palettes
        made_up(t, letter, states[0][0], shown, whole=whole)
    return t


READY = {}                                      # what `ready` made in this process, for the faults


def ready(job):
    """-> letter, what has to be seen with the small and with the fine blocks, the pack"""
    first, states, _, folder = job
    letter = chr(states[0][0][S('local.var.part')])
    key = letter, folder, tuple(zlib.crc32(bytes(m)) for m, _ in states)           # the made-up figures are those of these states
    if key not in READY:
        READY.clear()
        with tempfile.TemporaryDirectory() as t:
            at = folder_of(t, folder, letter, states)
            READY[key] = letter, Seen(at, letter, True), Seen(at, letter, False), Pack(at, letter)
    return READY[key]


def part_test(job, make=patched, ends=4):
    """One part with one of the two sets: -> its Counter. job: first memory, [(memory, registers)], small, a folder with the paintings or None. ends: every so manyth
    state goes to the end of play"""
    first, states, small, folder = job
    letter, of_small, of_fine, pack = ready(job)
    c, seen, other = Counter(), of_small if small else of_fine, scene.KIND_FINE if small else scene.KIND_SMALL
    build = Build(make(), first, letter, {CARD: pack.data(lambda part, kind: part == letter and kind == other)}, not small)
    c.update(build.c)
    c['parts loaded from a pack'] += 1
    if not build.painted:
        c['part %s: not painted!' % letter] += 1
        return c
    for i, (memory, registers) in enumerate(states):
        try:
            updates(build, seen, memory, registers, c, more=i % ends == 0)
        except ValueError as e:
            c['painted: %s!' % e] += 1
    titled(build, c, seen.pages['title'])
    screens(build, seen, *states[0], c)
    if c['T painted'] * SPEED > c['T original beside it']:
        c['part %s: slower than %.2f of the original!' % (letter, SPEED)] += 1
    return c


def titled(build, c, title):
    """The first title of all, before and after the part was loaded behind it. title: its picture, or a build without the line"""
    for i, (layer, sprites, screen) in enumerate(build.titles):
        when = 'the first title' if not i else 'the title behind which a part was loaded'
        if isinstance(title, Build):
            if (layer >= 0).any() or (sprites != title.titles[i][1]).any() or screen != title.titles[i][2]:
                c['%s: not as without the line!' % when] += 1
        else:
            differ(c, when, layer, title)
            differ(c, when + ', no sprites', sprites, np.full((192, 256), -1))
    if not isinstance(title, Build) and (build.dark or len(build.lit) != 1 or (build.lit[0] != title).any()):
        c['the first title is not steady!'] += 1


def alike(a, b, memory, registers, c, name):
    """Two updates in the build a and in b: the same memory, screen, registers, sprites and colours each time, and no Layer 2"""
    p, q = a.at(memory, registers), b.at(memory, registers)
    for u in range(2):
        got = []
        for m, n in (p, q):
            m.registers[15] = 77
            before = bytes(m.memory[hwaddr.SCREEN:hwaddr.ATTR])
            go(m, (DONE,), limit=9000000)
            go(m, (TOP,) + ENDS, limit=9000000)
            if (n.layer2() >= 0).any():
                c['%s: Layer 2 is on!' % name] += 1
            if n.sprites().max() < 0 and before == bytes(m.memory[hwaddr.SCREEN:hwaddr.ATTR]):
                c['%s: nothing was drawn!' % name] += 1
            got.append((m.memory[hwaddr.SCREEN:rastan.STACK], [m.registers[i] for i in rastan.CMP if i != 15], n.sprites().tolist(), n.slots, n.nr[7] & 3))
        if got[0] != got[1]:
            c['%s: not as without the line!' % name] += 1
        c['updates like the plain build\'s'] += 1
        if p[0].registers[24] != TOP:
            break


def without_test(job, make=patched):
    """The line off with the pack there, no pack, a wrong one, one without the part or with something damaged, with the colours on and off: what is not there is as in the
    build without the line, in play and page by page outside it, the rest is painted; with the line off the card is not touched. A pack without the finer set paints with
    the other one. job: as part_test's"""
    first, states, _, folder = job
    memory, registers = states[0]
    letter, small, fine, pack = ready(job)
    c, whole = Counter(), pack.data()
    page = lambda k: k == chr(65 + scene.PAGES_PART)
    panel = chr(65 + scene.PANEL_PART)
    # name: the line, the pack, 2 MB, the painted pages, the part painted, what with
    ways = {'the line off': (False, whole, True, (), False, fine), 'no pack': (True, None, True, (), False, fine),
            'a pack for another build': (True, pack.data(fits='rastan.parts.0'), False, (), False, small),
            'a pack without the part': (True, pack.data(lambda part, kind: part == letter), True, scene.OUTSIDE, False, fine),
            'a damaged part': (True, pack.damaged(), False, scene.OUTSIDE, False, small), 'a damaged part, 2 MB': (True, pack.damaged(), True, scene.OUTSIDE, False, fine),
            'a pack without the panel': (True, pack.data(lambda part, kind: part == panel), True, (), True, fine),
            'a pack without the pages': (True, pack.data(lambda part, kind: page(part)), False, (), True, small),
            'a page longer than the buffer': (True, pack.long('title'), True, ('castle', 'end'), True, fine),        # behind the buffer a part's pictures begin
            'a pack without the finer set': (True, pack.data(lambda part, kind: kind == scene.KIND_FINE), True, scene.OUTSIDE, True, small),
            **{'a damaged page, ' + k: (True, pack.damaged(k), k == 'castle', tuple(q for q in scene.OUTSIDE if q != k), True, fine if k == 'castle' else small) for k in scene.OUTSIDE}}
    for colours in (True, False):
        plain = Build(patched(False, colours), first, letter, {}, True)
        for i, (name, (on, data, big, pages, part, seen)) in enumerate(ways.items()):
            if part and i % 2 == colours:                                       # one with the colours on, the next with them off
                continue
            x, seen.framed = Counter(), 'panel' not in name
            build = Build(make(on, colours), first, letter, {CARD: data} if data else {}, big)
            x.update(build.c)
            if bool(build.painted) != part:
                x['painted!' if build.painted else 'not painted!'] += 1
            else:
                if not on and build.n.calls:
                    x['the card is read!'] += 1
                titled(build, x, seen.pages['title'] if 'title' in pages else plain)
                screens(build, seen, memory, registers, x, frozenset(pages), part, plain)
                if part:
                    updates(build, seen, memory, registers, x, 2)
                else:
                    alike(plain, build, memory, registers, x, 'play')
            seen.framed = True
            c.update({'%s: %s' % (name, k): v for k, v in x.items() if '!' in k and v})
            c.update({k: v for k, v in x.items() if k in ("updates like the plain build's", "pages like the plain build's")})
            c['builds with a part of the painting' if part or pages else 'builds without a painting'] += 1
    x = Counter()
    build = Build(make(), first, letter, {CARD: whole}, True)
    screens(build, fine, memory, registers, x, OUTSIDE, True, Build(patched(False), first, letter, {}, True), lose=True)
    c.update({'the end not read again: ' + k: v for k, v in x.items() if '!' in k and v})
    return c


def spoilt(was, now, on=True, colours=True):
    """The build with the bytes `was` (None: any) replaced by `now` (None: as they are); they are there once"""
    q = patched(on, colours)
    if len(was) != len(now):
        raise ValueError('%s: %s' % (was, now))
    pattern = re.compile(b''.join(b'.' if b is None else re.escape(bytes([b])) for b in was), re.S)
    bank = rastan.READER_PAGE // 2
    blocks = dict(code=bytes(q.code), screens=bytes(q.screens), scene=bytes(q.scene), reader=bytes(q.extra_banks[bank]))
    found = [(k, m.start()) for k, d in blocks.items() for m in pattern.finditer(d)]
    if len(found) != 1:
        raise ValueError('%d places with %s' % (len(found), ' '.join('..' if b is None else '%02X' % b for b in was)))
    name, at = found[0]
    data = bytearray(blocks[name])
    for i, b in enumerate(now):
        if b is not None:
            data[at + i] = b
    if name == 'reader':
        q.extra_banks[bank] = bytes(data)
    else:
        setattr(q, name, type(getattr(q, name))(data))
    return q


# fault: the bytes, what is planted there, and the kinds of state that show it (see `sample`)
FAULTS = {
    'the backdrop stands still': ([0xB5, 0x6F, 0x22, None, None, 0x2A], [0xAF, 0x6F, 0x22, None, None, 0x2A], 'any'),
    'the backdrop only of 8 rows': ([0xE6, 15, 0x87, 0xF6], [0xE6, 7, 0x87, 0xF6], 'any'),
    'the lower half of a block is its upper half': ([0x86, 0x4F, 0xE6, 3, 0x87], [0x86, 0x4F, 0xE6, 1, 0x87], 'any'),
    'see-through dots are not': ([0xCB, 0x79, 0xD9, 0xE1, 0xC2], [0xCB, 0x79, 0xD9, 0xE1, 0xDA], 'any'),
    'the second picture where the first is': ([0x28, 2, 0x3E, 0x30, 0x32], [0x28, 2, 0x3E, 0xB0, 0x32], 'any'),
    'no stones': ([0xFE, S('local.stone.cells') >> 8, 0x28], [0xFE, 0, 0x28], 'stone'),
    'a stone of the wrong cells': ([0xE6, 0x1E, 0xE3], [0xE6, 0x1C, 0xE3], 'stone'),
    'no swinging ropes': ([0xFD, 0xCB, 0, 0x46, 0xC4], [0xFD, 0xCB, 0, 0x7E, 0xC4], 'rope'),
    'the pieces of a rope at whole cells': ([0xFD, 0xCB, 3, 0x46, 0x28], [0xFD, 0xCB, 3, 0x46, 0x18], 'rope'),
    'painted figures do not turn': ([0xE6, 2, 0x87, 0x87, 0xB6], [0xE6, 0, 0x87, 0x87, 0xB6], 'turned'),
    'painted figures in one palette': ([0xE6, 2, 0x87, 0x87, 0xB6], [0xE6, 2, 0x87, 0x87, 0xB7], 'any'),
    'steps to the left go backwards': ([0x28, 2, 0xED, 0x44, 0xE6, 3], [0x28, 2, 0, 0, 0xE6, 3], 'steps to the left'),
    'the steps of the legs from its own record': ([0xFD, 0x7E, 0x2F, 0xE6, 3], [0xFD, 0x7E, 0x0E, 0xE6, 3], 'with its legs'),
    'every step by the place': ([0x10, 2, 0x87, 0x87, 0x07], [0, 0, 0x87, 0x87, 0x07], 'with its legs'),
    'an earlier figure covers a later one': ([0xED, 0x91, 0x15, 1], [0xED, 0x91, 0x15, 0x41], 'overlap'),
    'GAME OVER is not cut out of the figures': ([0xB7, 0xC4, None, None, 1, 0x5B, 0x80], [0xAF, 0xC4, None, None, 1, 0x5B, 0x80], 'over'),
    'changed over with the beam in the view': ([0x1B, 0x7A, 0xB3, 0xCA], [0x1B, 0x7A, 0xAF, 0xCA], 'beam'),
    'the bar never loses a cell': ([0xE6, 0x38, 0x28, 1], [0xE6, 0x38, 0, 0], 'lost'),
    'an empty place shows its thing': ([0xFE, 10, 0x3E, 0, 0x28, 1], [0xFE, 11, 0x3E, 0, 0x28, 1], 'any'),
    'every value of the panel is the first': ([0xDD, 0xBE, 8, 0x38], [0xDD, 0xBE, 8, 0x30], 'any'),
    'the letters four lines higher': ([0xC6, 4, 0x4F, 6, 0], [0xC6, 0, 0x4F, 6, 0], 'any'),
    'letters in the wrong colour': ([0xFE, 7, 0x20, 4], [0xFE, 7, 0x18, 4], 'any'),
    'the picture fades with the letters': ([0x16, scene.PANEL_FROM, 0x21], [0x16, 0, 0x21], 'any'),
    'the pages fade a step behind': ([0xD0, 0x34, 0x4E, 0x3A], [0xD0, 0x4E, 0x34, 0x3A], 'any'),
    'the menu keeps the line that was lit': ([0x3D, 0x21, None, None, 0xCC], [0xB7, 0x21, None, None, 0xCC], 'any'),
    'the menu lights the other lines': ([0x3E, 6, 0x32], [0x3E, 0, 0x32], 'any'),
    'the menu\'s lines while a part is read': ([0xED, 0x52, 0x20, None, 0x32], [0xED, 0x52, 0, 0, 0x32], 'any'),
    'the title is read again for the menu': ([0x20, None, 0x3A, None, None, 0x3D, 0xC8], [0x20, None, 0x3A, None, None, 0x3D, 0xC0], 'any'),
    'the hero\'s sprites on the painted pages': ([0xB7, 0xC0, 0x3A, 0, 0x20, 0xB7, 0xC8, 0xC3], [0xB7, 0, 0x3A, 0, 0x20, 0xB7, 0xC8, 0xC3], 'any'),
    'the plate a line lower': ([0x11, 0x50, None, 0x3E, 16, 0xD5], [0x11, 0x51, None, 0x3E, 16, 0xD5], 'any'),
    'play starts with an empty bar': ([0x3E, 17, 0x32], [0x3E, 1, 0x32], 'any'),
    'play starts with the view not black': ([0x06, 4, 0xCD], [0x06, 1, 0xCD], 'any'),
    'the pages over the menu in play': ([*LAYER2[:6]], [*MENU_PAGES, *LAYER2[2:6]], 'any'),
    'a 1 MB Next is taken for a bigger one': ([0x20, 15, 0xFE, 0xA5, 0x20, 11], [0, 0, 0xFE, 0xA5, 0, 0], 'small'),
    'the pack is not checked': ([0x2F, 0xBE, 0x37, 0xC0], [0x2F, 0xBF, 0x37, 0xC0], 'pack'),
    'the pack is read with the line off': ([0xB7, 0xCA, None, None, 0x3A, None, None, 0xD6, 0x41], [0xB7, 0xDA, None, None, 0x3A, None, None, 0xD6, 0x41], 'pack'),
    'the colours stay on where there is no painting': ([0x3A, None, None, 0x32, 0, 0x20, 0x1E, 143], [0x3A, None, None, 0x3A, 0, 0x20, 0x1E, 143], 'pack'),
    'a page is shown that could not be read': ([0xBB, 0x20, None, 0xD5], [0xBF, 0x20, None, 0xD5], 'pack'),
    'the end stays when it cannot be read again': ([0xB7, 0xC8, 0xAF, 0x32, None, None, 0x32, None, None, 0xC3], [0xB7, 0xC9, 0xAF, 0x32, None, None, 0x32, None, None, 0xC3], 'pack'),
    'an entry longer than the buffer is read': ([0x07, 0xDA], [0xB7, 0xDA], 'pack'),
}


KINDS_OF_STATE = 'stone', 'rope', 'turned', 'overlap', 'over', 'lost', 'steps to the left', 'with its legs'


def shows(memory, registers):
    """What a recorded state shows in its next update"""
    o = rastan.machine(memory, registers)
    f, out = Figures(o), {'any'}
    go(o, (COPIED,), f.at)
    go(o, (DONE,))
    m, ring, cells = o.memory, S('local.ring'), S('local.stone.cells')
    for q, s in zip(f.figures, f.steps):
        if KINDS[q[0]] in WALKERS and s['place'] != s['legs'] and 4 <= q[1] <= 24 and 4 <= q[2] <= 14:          # well inside the view
            if steps_by(KINDS[q[0]]) == 'legs' and s['own'] != s['legs']:
                out.add('with its legs')
            elif steps_by(KINDS[q[0]]) == 'place' and q[5] and s['place'] & 1:                # an even place is its own opposite
                out.add('steps to the left')
    if any(cells <= (m[a] | m[a + 1] << 8) < cells + scene.STONES * 9 for a in range(ring, ring + 1024, 2)):
        out.add('stone')
    ropes = S('local.rope.records')
    if any(m[ropes + 0x72 * j - 6] & 1 and any(m[ropes + 0x72 * j + 9 * k] & 1 for k in range(12)) for j in range(3)):
        out.add('rope')
    if any(q[5] for q in f.figures):
        out.add('turned')
    if any(KINDS[a[0]] != 'hero' and KINDS[b[0]] == 'hero' and abs(a[1] - b[1]) < 3 and abs(a[2] - b[2]) < 3 for a in f.figures for b in f.figures):
        out.add('overlap')
    columns, rows = rastan.TEXT
    if any(x < columns[-1] and x + w > columns[0] and y <= rows[-1] and y + h > rows[0] for _, x, y, w, h, *_ in f.figures):
        out.add('over')
    if any(not m[hwaddr.ATTR + 22 * 32 + 7 + i] & 0x38 for i in range(17)):
        out.add('lost')
    return out


def sample(states, n=SAMPLE):
    """n of a recording's states, evenly, and for each kind that they lack one that shows it, if the recording has it. -> [(memory, registers)], their kinds"""
    picks = list(dict.fromkeys(i * (len(states) - 1) // max(1, n - 1) for i in range(n)))
    has = {i: shows(*states[i]) for i in picks}
    for i in range(0, len(states), 2):
        if set(KINDS_OF_STATE) <= set().union(*has.values()):
            break
        if i not in has:
            kinds = shows(*states[i])
            if kinds - set().union(*has.values()):
                has[i] = kinds
    return [states[i] for i in sorted(has)], [has[i] for i in sorted(has)]


def _sample(states):
    return sample(states)


def _part(job):
    return part_test(job)


def _without(job):
    return without_test(job)


def _fault(work):
    """-> what catches the fault in one of the jobs, or None"""
    name, jobs = work
    was, now, kind = FAULTS[name]
    make = lambda on=True, colours=True: spoilt(was, now, on, colours)
    for job in jobs:
        try:
            c = without_test(job, make) if kind == 'pack' else part_test(job, make, ends=1)
        except (ValueError, KeyError, IndexError) as e:
            return name, repr(e)
        hit = next((k for k, v in c.items() if '!' in k and v), None)
        if hit:
            return name, hit
    return name, None


def prove(recordings, say, pool, short=False):
    """recordings: [(first memory, [(memory, registers)])], one a part. The check with both sets, the packs that are wrong, the planted faults. -> ok, {fault: its catch}.
    short: only the beginnings of the recordings are there: a thing they do not show is told, and its faults are left out"""
    picked = [(first, *x) for (first, _), x in zip(recordings, pool.imap(_sample, [s for _, s in recordings], 1))]
    total, bad, order = Counter(), Counter(), sorted(range(len(picked)), key=lambda i: -len(picked[i][1]))
    jobs = [(picked[i][0], picked[i][1], small, None) for i in order for small in (True, False)]
    for c in pool.imap_unordered(_part, jobs, 1):
        total.update({k: v for k, v in c.items() if '!' not in k and not k.startswith('T ') and 'dots off' not in k})
        total['slowest'] = max(total['slowest'], round(1000 * c['T painted'] / max(1, c['T original beside it'])))
        bad.update({k: v for k, v in c.items() if '!' in k and v})
    later = [i for i in order if chr(picked[i][1][0][0][S('local.var.part')]) != 'A'][:2]
    for c in pool.imap_unordered(_without, [(picked[i][0], picked[i][1][:1], False, None) for i in later], 1):
        total.update({k: v for k, v in c.items() if '!' not in k and 'dots off' not in k})
        bad.update({k: v for k, v in c.items() if '!' in k and v})
    lacks = [k for k in KINDS_OF_STATE if not any(k in kinds for _, _, all_kinds in picked for kinds in all_kinds)]
    say('Painted   : %s (made-up pictures read from a simulated card; %s; the slowest set of updates takes %.3f of the original\'s time%s)' % (
        'OK' if not bad else 'FAILED', ', '.join('%s %d' % (k, v) for k, v in sorted(total.items()) if k != 'slowest'), total['slowest'] / 1000, '; no state with: ' + ', '.join(lacks) if lacks else ''))
    for k, v in bad.most_common(12):
        say('  %s %d' % (k, v))
    works = []
    faults = {name: f for name, f in FAULTS.items() if not (short and f[2] in lacks)}
    for name, (_, _, kind) in faults.items():
        of = [(i, k) for i in order for k, kinds in enumerate(picked[i][2]) if kind in kinds or kind in ('beam', 'small', 'pack')]
        if kind == 'pack':
            use = [(picked[i][0], picked[i][1][:1], False, None) for i in later[:1]]
        else:
            few = {}
            for i, k in of:
                few.setdefault(i, []).append(k)
            use = [(picked[i][0], [picked[i][1][k] for k in ks[:2]], kind == 'small', None) for i, ks in list(few.items())[:6 if kind == 'beam' else 3]]
        works.append((name, use))
    caught = dict(pool.imap_unordered(_fault, works, 1))
    return not bad and (short or not lacks), {name: caught[name] for name in faults}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('rzx', nargs='+')
    ap.add_argument('--each', type=int, default=60, help='every so manyth update of a recording')
    ap.add_argument('--folder', help='the paintings, instead of made-up pictures')
    ap.add_argument('--stop', type=int, help='frames of a recording')
    a = ap.parse_args()
    ok = True
    for path in a.rzx:
        first, states, _, _ = rastan.recorded(path, a.stop, a.each)
        for small in (True, False):
            c = part_test((first, [x[1:] for x in states], small, a.folder))
            bad = {k: v for k, v in c.items() if '!' in k and v}
            ok &= not bad
            print(os.path.basename(path), 'small' if small else 'fine', 'OK' if not bad else 'FAILED', dict(c), flush=True)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
