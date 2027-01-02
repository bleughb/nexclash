"""A sprite design as data (design.json): read, checked for missing facts, and turned into what the steps of nexclash/designcheck.py ask for.

Every field and a made-up example: docs/DESIGN_CHECK.md. An address is a number or a text such as "0x9000"; a place that depends on
the moment is an expression over the registers (a, hl, ixl, ...), peek(address) and peekw(address): "x": "b * 8 + (c & 7)".
What no data form covers (a game with its own way of building a picture) goes into a Python file beside the design, named by "model";
its functions replace the ones of `Design` with the same name.
"""
import ast
import collections
import copy
import importlib.util
import json
import os
import re
import types

import numpy as np

from . import designsim as sim

COLOURS = 'black blue red magenta green cyan yellow white'.split()
# field: what a design must say before it is ready. An empty list is an answer ("looked, there is none"); a field left out is not.
REQUIRED = {'figures': 'every picture the design turns into a sprite', 'draws': 'the places that draw a figure, with x, y and picture',
            'player': 'the kind of the figure the player moves', 'most_figures': 'the most figures shown at once', 'hooks': 'the addresses the build patches',
            'sites': 'the planned site names', 'free': 'memory the build takes', 'tail': 'where the start-up tail goes', 'rom_ok': 'ROM reads and calls the design handles',
            'proof': 'where the picture is ready without figures and with them'}
FILLED = ('figures', 'draws', 'hooks', 'sites', 'free', 'player', 'tail', 'proof', 'most_figures')      # an empty answer is no answer here
FIGURE = ('name', 'kind', 'picture', 'width', 'lines', 'planes', 'colour')
DRAW = ('at', 'x', 'y', 'picture')
OPS = {ast.Add: '+', ast.Sub: '-', ast.Mult: '*', ast.FloorDiv: '//', ast.Mod: '%', ast.BitAnd: '&', ast.BitOr: '|', ast.BitXor: '^',
       ast.LShift: '<<', ast.RShift: '>>'}


class Bad(ValueError):
    """The design file says something that cannot be read."""


class Place(int):
    """An address at 0xC000 or above with the bank its code stands in, "bank4:0xF0B5": a replay stops there only while that bank is paged in."""

    def __new__(cls, a, bank):
        q = super().__new__(cls, a)
        q.bank = bank
        return q

    def __add__(self, n):
        return Place(int(self) + n, self.bank)

    def __sub__(self, n):
        return Place(int(self) - n, self.bank)

    def __reduce__(self):
        return Place, (int(self), self.bank)


def num(v):
    m = re.fullmatch(r'bank([0-7]):(\w+)', v.strip()) if isinstance(v, str) else None
    if m and int(m.group(2), 0) < 0xC000:
        raise Bad('"%s": a bank is said only for an address at 0xC000 or above' % v)
    return Place(int(m.group(2), 0), int(m.group(1))) if m else int(v, 0) if isinstance(v, str) else int(v)


REGS = set(sim.NAMES) | set(sim.PAIRS)


def expression(text):
    """-> f(m): the value of the text for the machine m. Registers, numbers, peek, peekw, arithmetic, comparisons, `A if B else C`."""
    if isinstance(text, (int, float)):
        return lambda m: int(text)
    try:
        tree = ast.parse(text.strip(), mode='eval')
    except SyntaxError:
        raise Bad('"%s" is no expression' % text) from None
    names = set()
    good = (ast.Expression, ast.BinOp, ast.UnaryOp, ast.USub, ast.Not, ast.Invert, ast.BoolOp, ast.And, ast.Or, ast.Compare, ast.IfExp, ast.Call,
            ast.Name, ast.Load, ast.Constant, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE) + tuple(OPS)
    for q in ast.walk(tree):
        if not isinstance(q, good) or isinstance(q, ast.Constant) and not isinstance(q.value, int):
            raise Bad('"%s": %s is not allowed in an expression' % (text, type(q).__name__))
        if isinstance(q, ast.Call) and not (isinstance(q.func, ast.Name) and q.func.id in ('peek', 'peekw') and len(q.args) == 1 and not q.keywords):
            raise Bad('"%s": only peek(address) and peekw(address) can be called' % text)
        if isinstance(q, ast.Name) and q.id not in ('peek', 'peekw'):
            if q.id.lower() not in REGS:
                raise Bad('"%s": %s is no register' % (text, q.id))
            names.add(q.id)
    code = compile(tree, '<design>', 'eval')
    return lambda m: int(eval(code, {'__builtins__': {}}, dict({n: m.reg(n) for n in names}, peek=m.peek, peekw=m.peekw)))


def colour(text):
    """'bright cyan' -> 13"""
    w = str(text).lower().split()
    if not w or w[-1] not in COLOURS or w[:-1] not in ([], ['bright']):
        raise Bad('colour "%s": say one of %s, with "bright " before it or not' % (text, ', '.join(COLOURS)))
    return COLOURS.index(w[-1]) + 8 * (len(w) == 2)


def spans(lo_hi):
    """'0x9000-0x90FF' or 'bank4:0xC000-0xC0FF' -> CPU first, last, physical first"""
    head, _, q = lo_hi.rpartition(':')
    lo, hi = (int(x, 16) for x in q.split('-'))
    bank = int(head[4:]) if head else {0: 8, 1: 5, 2: 2, 3: 0}[lo >> 14]
    return lo, hi, bank * 0x4000 + (lo & 0x3FFF)


def place(bank, a):
    """The physical address of a picture at CPU address a (bank: the one paged in at 0xC000, or None)."""
    return ({1: 5, 2: 2, 3: 0}[a >> 14] if bank is None else bank) * 0x4000 + (a & 0x3FFF)


class Figure:
    """Pictures of one kind and format: `planes` ink / mask / dark (a set bit is a dark dot), `by` block, row or byte."""

    def __init__(self, q, i):
        lack = [k for k in FIGURE if k not in q]
        if lack:
            raise Bad('figures[%d] (%s) lacks %s' % (i, q.get('name', '?'), ', '.join(lack)))
        self.name, self.kind, self.colour = q['name'], q['kind'], colour(q['colour'])
        self.w, self.h, self.planes, self.by = int(q['width']), int(q['lines']), list(q['planes']), q.get('by', 'block')
        self.order, self.mirror, self.bank = q.get('order', 'down'), bool(q.get('mirror')), q.get('bank')
        self.black = bool(q.get('black'))                 # it has no lit dot, and that is right
        self.mirrored = bool(q.get('mirrored'))           # the game turns the picture left to right in its own memory
        self.mask, self.mask_at = q.get('mask', 'scenery'), num(q['mask_at']) if 'mask_at' in q else None
        if set(self.planes) - {'ink', 'mask', 'dark'} or not {'ink', 'dark'} & set(self.planes) or self.by not in ('block', 'row', 'byte') \
                or self.order not in ('down', 'up', 'columns', 'cells') or self.mask not in ('scenery', 'body'):
            raise Bad('figures[%d] (%s): planes, by, order or mask is none of those in docs/DESIGN_CHECK.md' % (i, self.name))
        p = q['picture']
        if isinstance(p, dict):
            p = [num(p['first']) + num(p['step']) * k for k in range(int(p['count']))]
        self.at = [num(x) for x in (p if isinstance(p, list) else [p])]
        self.names = q.get('names') or ([self.name] if len(self.at) == 1 else ['%s %d' % (self.name, k + 1) for k in range(len(self.at))])
        if len(self.names) != len(self.at):
            raise Bad('figures[%d] (%s): %d names for %d pictures' % (i, self.name, len(self.names), len(self.at)))
        self.size, self._turned = self.w * self.h * len(self.planes), None

    def turned(self):
        """The same pictures drawn left to right the other way (a draw with "mirror")"""
        if self._turned is None:
            self._turned = copy.copy(self)
            self._turned.mirror = not self.mirror
        return self._turned

    def _rows(self, b):
        """The bytes of one plane in the game's order -> lines from the top, dots from the left"""
        if self.order == 'columns':
            b = b.reshape(self.w, self.h).T
        elif self.order == 'cells':
            b = b.reshape(self.h // 8, self.w, 8).transpose(0, 2, 1).reshape(self.h, self.w)
        else:
            b = b.reshape(self.h, self.w)
        o = np.unpackbits(b[::-1] if self.order == 'up' else b, axis=1)
        return o[:, ::-1] if self.mirror else o

    def decode(self, view, a):
        """-> (lit dots 0 / 1, body True / False) of the picture at CPU address a of a 64K view"""
        n, one = len(self.planes), self.w * self.h
        v = view[(a + np.arange(one * n)) & 0xFFFF]
        if self.by == 'byte':
            v = [v[k::n] for k in range(n)]
        elif self.by == 'row':
            v = [v.reshape(self.h, n, self.w)[:, k].ravel() for k in range(n)]
        else:
            v = [v[k * one:(k + 1) * one] for k in range(n)]
        got = {k: self._rows(q) for k, q in zip(self.planes, v)}
        if self.mask_at is not None:
            got['mask'] = self._rows(view[(self.mask_at + np.arange(one)) & 0xFFFF])
        body = None if 'mask' not in got else (got['mask'] == 0) if self.mask == 'scenery' else got['mask'] == 1
        if 'ink' in got:
            ink = got['ink']
            return ink, ink == 1 if body is None else body | (ink == 1)
        body = np.ones_like(got['dark'], bool) if body is None else body
        return (body & (got['dark'] == 0)).astype(np.uint8), body

    def view(self, m):
        """The 64K this picture is read from: its own bank at 0xC000 when it names one."""
        v = m.view()
        if self.bank is not None:
            v[0xC000:] = m.mem[self.bank * 0x4000:(self.bank + 1) * 0x4000]
        return v


class Fault:
    """One planted fault: '' none, a the commonest kind left out, b the rarest left out, c the commonest one dot to the right, d neighbours in
    the order swapped, e the commonest with another kind's picture, f the change shown two frames late."""

    def __init__(self, mode='', com=None, rare=None):
        self.mode, self.com, self.rare = mode, com, rare
        self.n, self.done, self.prev = collections.Counter(), 0, {}
        self.late = 2 if mode == 'f' else 0

    def gone(self, k):
        k = str(k)
        self.n[k] += 1
        q = self.mode == 'a' and k == self.com or self.mode == 'b' and k == self.rare
        self.done += q
        return q

    def right(self, k):
        q = self.mode == 'c' and str(k) == self.com
        self.done += q
        return q

    def pairs(self, seq):
        if self.mode != 'd':
            return seq
        out = []
        for i in range(0, len(seq) - 1, 2):
            out += [seq[i + 1], seq[i]]
            self.done += 1
        return out + (list(seq[-1:]) if len(seq) % 2 else [])

    def on_list(self, seq, kind, shift):
        """The figures of one picture, back to front -> the same with the fault in it"""
        return self.pairs([shift(q) if self.right(kind(q)) else q for q in seq if not self.gone(kind(q))])

    def on_put(self, b, k, f):
        """For a model that draws figure by figure: f() draws one of kind k into b (one dot an entry)"""
        if self.gone(k):
            return
        was = b.copy() if self.right(k) else None
        f()
        if was is not None:
            moved, v = was != b, b.copy()
            q = np.roll(moved, 1)
            b[:] = was
            b[q] = np.roll(v, 1)[q]
        if self.mode == 'd':
            p = self.prev.get(id(b))
            self.prev[id(b)] = f
            if p:
                p()
                self.done += 1


def judge(events, line=224, frame=69888, top=64):
    """events: (lines, original(y), design(y)): the T, from the start of a frame, at which picture line y changes -> computed counts"""
    def seen(t, y):
        return -(-(t - ((top + y) * line + 16)) // frame)
    c = collections.Counter()
    for rows, old, new in events:
        c['changes'] += 1
        for y in rows:
            d = seen(new(y), y) - seen(old(y), y)
            c.update(lines=1, early=d == -1, late=d == 1, two=abs(d) > 1)
    return c


def cut(dots):
    """A set of dots -> 16 x 16 tiles: strips of 16 lines from the top, in each strip tiles from the left dot"""
    out, L = [], set(dots)
    while L:
        y = min(q[1] for q in L)
        strip = {q for q in L if q[1] < y + 16}
        L -= strip
        while strip:
            x = min(q[0] for q in strip)
            out.append((x, y))
            strip = {q for q in strip if q[0] >= x + 16}
    return out


def tiles(mask):
    """The dots of one figure -> (its 16 x 16 tiles, the tiles with 1 dot of margin all round)"""
    dots = {(int(x), int(y)) for y, x in np.argwhere(np.asarray(mask, bool))}
    return len(cut(dots)), len(cut({(x + i, y + j) for x, y in dots for i in (-1, 0, 1) for j in (-1, 0, 1)}))


class Sprites:
    """The most sprites (tiles with the margin) one game picture asked for in a replay, and its frame."""

    def __init__(self):
        self.most, self.frame, self.pictures, self._had = 0, 0, 0, {}
        self.box, self.box_at = (0, 0), (0, 0)           # the widest and the highest stretch the figures of one picture took, with their frames

    def span(self, n, dots):
        """One game picture at frame n: every dot any figure has in it, one mask (for a design with a grid)"""
        dots = np.asarray(dots, bool)
        size = [int(q[-1] - q[0]) + 1 if len(q) else 0 for q in (np.nonzero(dots.any(0))[0], np.nonzero(dots.any(1))[0])]
        self.box_at = tuple(n if v > w else f for v, w, f in zip(size, self.box, self.box_at))
        self.box = tuple(map(max, size, self.box))

    def add(self, n, masks):
        """One game picture at frame n: the dots of each of its figures, a mask each"""
        total = 0
        for q in masks:
            q = np.asarray(q, bool)
            k = q.shape, q.tobytes()
            if k not in self._had:
                self._had[k] = tiles(q)[1]
            total += self._had[k]
        self.pictures += 1
        if total > self.most:
            self.most, self.frame = total, n


def sprite_answer(q):
    """The design's "sprites": None, {"grid": [columns, rows]} or {"layer2": "why"}"""
    if q is None:
        return None
    if isinstance(q, dict) and list(q) == ['grid'] and isinstance(q['grid'], list) and len(q['grid']) == 2 and all(type(v) is int and v > 0 for v in q['grid']):
        return q
    if isinstance(q, dict) and list(q) == ['layer2'] and isinstance(q['layer2'], str) and q['layer2'].strip():
        return q
    raise Bad('sprites is {"grid": [columns, rows]} or {"layer2": "why"}')


SCREEN_ROW = np.array([(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(192)])


class Check:
    """The replay proof of a design in data form: the picture without figures, the draws since, and the picture as the game shows it."""

    def __init__(self, design, fault=None, sink=None):
        self.D, self.F, self.sink, self.P = design, fault or Fault(), sink, design.window
        self.S, self.notes, self.kinds = collections.Counter(un=0, p=0, fig=0), [], collections.Counter()
        self.clean, self.items, self.waiting = None, None, False
        self.sprites = Sprites()

    def hit(self, n, m):
        pc, P = m.reg('pc'), self.P
        if pc in P.start:
            self.clean, self.items = P.bits(m), []
        for d in self.D.draw_at.get(pc, ()):
            if self.items is not None and d.when(m):
                self.items.append((d.x(m), d.y(m), d.picture(m), bool(d.mirror(m))))
        if pc in P.shown and self.items is not None:
            self.shown(n, m)
            self.items = None

    def bad(self, n, what, d):
        if d:
            self.S['un'] += d
            self.notes.append((n, what, d))

    def shown(self, n, m):
        view, rows = {}, []
        for x, y, a, *turned in self.items:
            f = self.D.by_picture.get(a)
            if f is not None and any(turned):
                f = f.turned()
            if f is None:
                self.bad(n, 'picture %04X is not in figures' % a, 1)
                continue
            if f.bank not in view:
                view[f.bank] = f.view(m)
            rows.append([f, a, x, y, view[f.bank]])
        rows = self.F.on_list(rows, lambda q: q[0].kind, lambda q: q[:2] + [q[2] + 1] + q[3:])
        if self.F.mode == 'e' and rows:
            other = next((f for f in self.D.figures if f.kind != self.F.com and (f.w, f.h) == (rows[0][0].w, rows[0][0].h)), None)
            for q in rows:
                if other and q[0].kind == self.F.com:
                    q[0], q[1], q[-1] = other, other.at[0], other.view(m)   # its own memory: a model's picture reads none
                    self.F.done += 1
        b, own = self.compose(rows)
        self.S['p'] += 1
        self.S['fig'] += len(rows)
        self.S['most'] = max(self.S['most'], len(rows))
        seen = []                                        # the figures with a dot inside the window, whole
        for k, (f, a, x, y, v) in enumerate(rows):
            if -f.h < y - self.P.top < b.shape[0] and -f.w * 8 < x - self.P.left < b.shape[1]:
                ink, body = f.decode(v, a)
                seen.append((ink == 1) | (body == 1))
        self.sprites.add(n, seen)
        self.sprites.span(n, own > 0)
        for f, a, *_ in rows:
            self.kinds[a] += 1
        self.bad(n, 'dots', int((b != self.P.bits(m)).sum()))
        self.S['paper'] += int(((own > 0) & (b == 1) & ink_is_paper(m, self.P, b.shape)).sum())      # step proof, "paper"
        if self.sink:
            self.sink(n, m, rows, own, b)

    def compose(self, rows):
        """-> (dots, owner of each dot: 0 the scenery, k the k-th figure)"""
        b, own, how = self.clean.copy(), np.zeros(self.clean.shape, np.int16), self.P.draw
        H, W = b.shape
        for k, (f, a, x, y, view) in enumerate(rows):
            ink, body = f.decode(view, a)
            x, y = x - self.P.left, y - self.P.top
            r0, r1, c0, c1 = max(0, -y), min(f.h, H - y), max(0, -x), min(f.w * 8, W - x)
            if r0 >= r1 or c0 >= c1:
                continue
            i = ink[r0:r1, c0:c1]
            z = (slice(y + r0, y + r1), slice(x + c0, x + c1))
            q = body[r0:r1, c0:c1] if how == 'mask' else i == 1
            if how == 'xor':
                b[z] ^= i
            else:
                b[z] = np.where(q, i, b[z])
            own[z] = np.where(q, k + 1, own[z])
        return b, own


class Window:
    """The picture the proof compares: a buffer of the game or the screen itself."""

    def __init__(self, q):
        lack = [k for k in ('start', 'shown') if k not in q]
        if lack:
            raise Bad('proof lacks %s' % ', '.join(lack))
        self.start, self.shown = ({num(x) for x in (v if isinstance(v, list) else [v])} for v in (q['start'], q['shown']))
        self.buffer = None if q.get('buffer', 'screen') == 'screen' else num(q['buffer'])
        self.bytes, self.lines = int(q.get('bytes', 32)), int(q.get('lines', 192))
        self.left, self.top, self.up, self.draw = int(q.get('left', 0)), int(q.get('top', 0)), q.get('rows') == 'up', q.get('draw', 'mask')
        if self.draw not in ('mask', 'or', 'xor'):
            raise Bad('proof: draw is mask, or, or xor')
        self.screen = q.get('rows') == 'screen'
        if self.screen and (self.bytes, self.lines) != (32, 192):
            raise Bad('proof: a buffer with its rows laid out like the screen has 32 bytes and 192 lines')

    def bits(self, m):
        if self.buffer is None:
            v = m.scr()[SCREEN_ROW[self.top:self.top + self.lines, None] + self.left // 8 + np.arange(self.bytes)[None, :]]
        else:
            v = m.view()[(self.buffer + np.arange(self.bytes * self.lines)) & 0xFFFF].reshape(self.lines, self.bytes)
            v = v[SCREEN_ROW // 32] if self.screen else v[::-1] if self.up else v
        return np.unpackbits(v, axis=1)

    def attributes(self, m):
        """The attribute under each dot of the window."""
        a = np.zeros((self.lines, self.bytes * 8), np.uint8)
        at = m.scr()[6144:].reshape(24, 32).repeat(8, 0).repeat(8, 1)
        q = at[max(0, self.top):self.top + self.lines, max(0, self.left):self.left + self.bytes * 8]
        a[:q.shape[0], :q.shape[1]] = q
        return a


def ink_is_paper(m, P, shape):
    """Which dots of the window lie in a cell of the screen whose ink is its paper"""
    at = m.scr()[6144:6912]
    cell = ((at & 7) == (at >> 3 & 7)).reshape(24, 32)
    y, x = P.top + np.arange(shape[0]), P.left + np.arange(shape[1])
    return cell[np.clip(y // 8, 0, 23)[:, None], np.clip(x // 8, 0, 31)[None, :]] & ((y >= 0) & (y < 192))[:, None] & ((x >= 0) & (x < 256))[None, :]


def beside(ink, rows, own, dots, P):
    """[(kind, does a quarter of the scenery's lit dots within 16 dots of the figure have the figure's commonest ink)] of one picture. Cells
    any figure stands in say nothing: the game may have coloured them for it. No entry for a figure with nothing lit beside it."""
    out, (h, w) = [], own.shape
    up, across = P.top % 8, P.left % 8
    cells = np.zeros(((h + 14) // 8 + 1, (w + 14) // 8 + 1), bool)
    y, x = np.nonzero(own > 0)
    cells[(y + up) // 8, (x + across) // 8] = True
    free = (own == 0) & (dots == 1) & ~cells.repeat(8, 0).repeat(8, 1)[up:up + h, across:across + w]
    for k, f in enumerate(rows):
        y, x = np.nonzero(own == k + 1)
        lit = ink[(own == k + 1) & (dots == 1)]
        if not len(lit):
            continue
        near = slice(max(y.min() - 16, 0), y.max() + 17), slice(max(x.min() - 16, 0), x.max() + 17)
        there = ink[near][free[near]]
        if len(there):
            out.append((f[0].kind, bool((there == np.bincount(lit).argmax()).mean() >= .25)))
    return out


class Design:
    """The design of one game. Upper-case names are the ones the steps read; None or absent: the design does not say."""

    def __init__(self, data, recordings=(), folder='.'):
        self.data, self.folder = data, folder
        if not isinstance(data, dict):
            raise Bad('a design is one JSON object')
        self.GAME = data.get('game', 'design')
        self.RECS = list(recordings) or [os.path.join(folder, r) for r in data.get('recordings', [])]
        self.missing = ['%s (%s)' % (k, w) for k, w in REQUIRED.items() if k not in data or k in FILLED and not data[k]]
        self.figures = [Figure(q, i) for i, q in enumerate(data.get('figures', []))]
        self.by_picture = {a: f for f in self.figures for a in f.at}
        self.player = data.get('player')
        if self.player and self.figures and self.player not in {f.kind for f in self.figures}:
            raise Bad('player "%s" is the kind of no figure' % self.player)
        for field, name in (('free', 'FREE'), ('rom_free', 'ROMFREE'), ('sites', 'SITES'), ('constant', 'CONSTANT'), ('picture_memory', 'PICTURE_MEMORY')):
            setattr(self, name, list(data.get(field, [])))
        for field, name in (('hooks', 'HOOKS'), ('not_pictures', 'NOT_PICTURES')):
            setattr(self, name, [num(a) for a in data.get(field, [])])
        self.TAIL, self.MOST_FIGURES = data.get('tail', ''), int(data.get('most_figures', 0) or 0)
        self.ROM_OK = [a if isinstance(a, str) and '-' in a else num(a) for a in data.get('rom_ok', [])]
        self.EXITS = {num(a): v for a, v in data.get('unused_behind', {}).items()}
        self.CHANGES = {num(a): v for a, v in data.get('changes', {}).items()}
        e = data.get('edges', {})
        self.EDGE_L, self.EDGE_W = e.get('area', (0, 256))
        self.EDGES, self.EDGES_NEVER = dict(e.get('handled', {})), dict(e.get('never', {}))
        for k, why in self.EDGES_NEVER.items():
            if k not in ('x248', 'over', 'left', 'hidden') or not isinstance(why, str) or not why.strip() or k in self.EDGES:
                raise Bad('edges never "%s": a side (x248, over, left, hidden) that is not in handled, with its reason' % k)
        q = data.get('repaired')
        self.REPAIRED = (num(q['by']), num(q['at'])) if q else None
        self.LOADED = [(q['range'], expression(q['level'])) for q in data.get('loaded', [])]
        self.SPRITES = sprite_answer(data.get('sprites'))
        self.PICS = [(f.bank, a, f.w, f.h, len(f.planes)) for f in self.figures for a in f.at]
        self.KEYS = [k.split() for k in data.get('keys', [])]
        self.TIMER, self.LAST = int(data.get('timer', 6000)), int(data.get('fault_frames', 20000))
        self._draws(data.get('draws', []))
        self.DRAWERS = [self._drawer(q) for q in data.get('drawers', [])]
        self.window = Window(data['proof']) if data.get('proof') and 'model' not in data['proof'] else None
        if 'in_play' in data:
            self.in_play = expression(data['in_play'])
        self.timing = data.get('timing')
        if data.get('model'):
            self._model(os.path.join(folder, data['model']))
        for g in self.FREE + self.ROMFREE + self.CONSTANT + self.PICTURE_MEMORY + [g for g, _ in self.LOADED] + ([self.TAIL] if self.TAIL else []):
            try:
                spans(g)
            except (ValueError, KeyError):
                raise Bad('"%s" is no range: write 0x9000-0x90FF or bank4:0xC000-0xC0FF' % g) from None

    def _draws(self, rows):
        self.draw_at, self.PLOTS, self.PICTURE_PLACES = collections.defaultdict(list), {}, {}
        for i, q in enumerate(rows):
            lack = [k for k in DRAW if k not in q]
            if lack:
                raise Bad('draws[%d] lacks %s' % (i, ', '.join(lack)))
            d = types.SimpleNamespace(when=expression(q.get('when', 1)), mirror=expression(q.get('mirror', 0)), **{k: expression(q[k]) for k in ('x', 'y', 'picture')})
            size = [expression(q[k]) if k in q else None for k in ('dots', 'lines')]
            d.lines = size[1]
            at = num(q['at'])
            self.draw_at[at].append(d)

            def plot(m, at=at, size=size):
                for d in self.draw_at[at]:
                    if d.when(m):
                        f = self.by_picture.get(d.picture(m))
                        w, h = (s(m) if s else v for s, v in zip(size, (f.w * 8, f.h) if f else (8, 8)))
                        return d.x(m), d.y(m), w, h
                return None
            self.PLOTS[at] = plot
            if 'place' in q:
                self.PICTURE_PLACES[at] = lambda m, d=d, p=expression(q['place']): (p(m), d.picture(m)) if d.when(m) else None

    @staticmethod
    def _drawer(q):
        key, t, r = [expression(x) for x in q['key']], q.get('t'), expression(q['r'])
        t = expression(t) if t is not None else None

        def force(values):
            def f(m):
                for k, v in values.items():
                    if k.lower() in REGS:
                        m.reg(k, num(v))
                    else:
                        m.poke(num(k), num(v))
            return f
        return dict(name=q['name'], entry=num(q['entry']), exit=num(q['exit']) if 'exit' in q else None, key=lambda m: tuple(f(m) for f in key), want=lambda m: (t(m) if t else None, r(m)),
                    must=[tuple(int(x) for x in k) for k in q.get('must', [])], force=[force(v) for v in q.get('force', [])])

    def _model(self, path):
        sp = importlib.util.spec_from_file_location('design_model', path)
        mod = importlib.util.module_from_spec(sp)
        mod.design, mod.Fault = self, Fault
        mod.judge = lambda events: judge(events, *self.beam_times())
        sp.loader.exec_module(mod)
        for k, v in vars(mod).items():
            own = callable(v) and getattr(v, '__module__', '') == 'design_model'
            if own and k in vars(self) and not callable(vars(self)[k]):
                raise Bad('the model %s has a function "%s", a name the design holds its own %s under: rename the function' % (
                    os.path.basename(path), k, k))
            if not k.startswith('_') and (own or k.isupper()):
                setattr(self, k, v)

    def beam_times(self):
        """-> (T a line, T a frame, lines before the first screen line) of the machine the recording was made on"""
        return sim.openstart(self.RECS[0]).times

    # --- what the steps call; a model file may bring its own ---
    def stops(self):
        return sorted(set(self.draw_at) | self.window.start | self.window.shown)

    def check(self, fault, sink=None):
        return Check(self, fault, sink)

    def shape(self, m, a):
        """The figure a draw with the picture value `a` puts up now -> (kind, ink dots, body, dots right and down of x, y) or None
        (the steps list and hidden). A model file replaces it for pictures no "figures" entry can say."""
        f = self.by_picture.get(a)
        if f is None:
            return None
        ink, body = f.decode(f.view(m), a)
        return f.kind, ink, body, 0, 0

    def identities(self):
        """[(label, lit dots, body, colour, kind)] of every picture"""
        m = sim.openstart(self.RECS[0])
        return [('%X %s' % (a, n),) + f.decode(f.view(m), a) + (f.colour, f.kind) for f in self.figures for a, n in zip(f.at, f.names)]

    def _seen(self, step, use):
        """use(frame, machine, figures, owner, dots) at every `step`-th picture with figures"""
        k = [0]

        def sink(n, m, rows, own, dots):
            k[0] += 1
            if rows and k[0] % step == 0:
                use(n, m, rows, own, dots)
        c = self.check(Fault(), sink)
        sim.walk(self.RECS[0], self.stops(), c.hit)

    def kind_colours(self):
        """-> ({kind: Counter of the attributes under its lit dots}, the same under the scenery's)"""
        per, ground = collections.defaultdict(collections.Counter), collections.Counter()
        self.beside = collections.defaultdict(collections.Counter)      # {kind: {True: pictures in which the scenery beside it has its colour too, False: not}}

        def use(n, m, rows, own, dots):
            at = self.window.attributes(m)
            for kind, same in beside(at & 7, rows, own, dots, self.window):
                self.beside[kind][same] += 1
            for c, q in [(ground, (own == 0) & (dots == 1))] + [(per[f[0].kind], (own == k + 1) & (dots == 1)) for k, f in enumerate(rows)]:
                v, z = np.unique(at[q] & 71, return_counts=True)
                for x, y in zip(v.tolist(), z.tolist()):
                    c[x] += y
        self._seen(4, use)
        return per, ground

    def own_colour(self):
        per, ground = self.kind_colours()
        return per.get(self.player, collections.Counter()), ground

    def pictures(self):
        """[(frame, RGB picture with the player's lit dots in the marker colour (1, 2, 3), (figure number of each lit dot or 0, [kind of figure 1,
        2, ..]))], about 400 over the recording"""
        out, every = [], max(1, len(sim.recframes(self.RECS[0])) // 400)

        def use(n, m, rows, own, dots):
            if n < len(out) * every:
                return
            mine = np.isin(own, [k + 1 for k, f in enumerate(rows) if f[0].kind == self.player]) & (dots == 1)
            at, P = self.window.attributes(m), np.zeros(dots.shape + (3,), np.uint8)
            P[:] = PALETTE[np.where(dots == 1, at & 7, at >> 3 & 7) | at >> 3 & 8]
            P[mine] = (1, 2, 3)
            out.append((n, P, (np.where(dots == 1, own, 0).astype(np.uint8), [f[0].kind for f in rows])))
        self._seen(1, use)
        return out

    def beam(self, fault):
        """Copy times of the original against a design that changes the whole window in the first moment it is not shown. timing:
        {at, first_t, line_t, up, new_t}; needs the lines of the window the figures stand on."""
        q, P, ev = self.timing, self.window, []
        line_t, frame, top = self.beam_times()
        rows = [[]]

        def sink(n, m, figs, own, dots):
            rows[0] = [P.top + int(y) for y in np.nonzero((own > 0).any(1))[0]]
        c, at = self.check(Fault(), sink), num(q['at'])
        first, line, new, up = int(q['first_t']), float(q['line_t']), int(q['new_t']), bool(q.get('up'))

        def hit(n, m):
            c.hit(n, m)
            if m.reg('pc') == at:
                t = sim.T(m) - m.t0
                a, end = t % frame, (top + P.top + P.lines) * line_t
                s = a if a >= end or a <= (top + P.top) * line_t - new else end
                ev.append((rows[0], lambda y, t=t: t + first + (P.top + P.lines - 1 - y if up else y - P.top) * line, lambda y, z=t - a + s + fault.late * frame: z))
                rows[0] = []
        sim.walk(self.RECS[0], self.stops() + [at], hit)
        return judge(ev, line_t, frame, top)


def holding(design, m):
    """-> a mark for each physical byte that can hold a figure's dots: the screen's bitmap (both of a 128K) and the buffer the figures are
    drawn into (the step readers)."""
    hot = bytearray(sim.SIZE)
    for bank in (5, 7) if m.is128 else (5,):
        hot[bank * 0x4000:bank * 0x4000 + 6144] = b'\x01' * 6144
    w = design.window
    if w is not None and w.buffer is not None:
        for k in range(w.bytes * w.lines):
            hot[m.ph(w.buffer + k & 0xFFFF)] = 1
    return hot


PALETTE = np.array([[215 * (c >> 1 & 1), 215 * (c >> 2 & 1), 215 * (c & 1)] for c in range(8)]
                   + [[255 * (c >> 1 & 1), 255 * (c >> 2 & 1), 255 * (c & 1)] for c in range(8)], np.uint8)


def read(path, recordings=()):
    """-> Design; Bad with the reason when the file cannot be read"""
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise Bad('%s: %s' % (os.path.basename(path), e)) from None
    try:
        return Design(data, recordings, os.path.dirname(os.path.abspath(path)))
    except (KeyError, TypeError, ValueError) as e:
        raise Bad('%s: %s' % (os.path.basename(path), 'a field is missing: %s' % e if isinstance(e, KeyError) else e)) from None
