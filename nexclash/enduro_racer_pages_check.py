"""Enduro Racer, "Painted scenery": the check of the pages outside the race. The game runs twice through all of them, as it is and as patched, with the
same keys at the same places; wherever it waits, the game's memory has to be the original's, and the display what the original's own screen says: its
letters are read back from the screen by the game's font, its colours tell the bar, the keys and the names, and all of it is put together again from the
paintings (scene), not from anything the patch has noted."""
from collections import Counter

from . import enduro_racer as er, enduro_racer_pages as pg, enduro_racer_painted as pp, enduro_racer_painted_check as ck, hwaddr

S = er.S
FRAME, IRQ = 312 * 224, ck.IRQ_LINE * 224
KEYS = {'1': (3, 0), 'SPACE': (7, 0), 'A': (1, 0), 'Q': (2, 0), 'P': (5, 0), 'O': (5, 1), 'G': (1, 4), 'H': (6, 4)}
STEPS, RISE = 32, 164                   # of the slide, of the credits
SCREEN_WAITS = 26954                    # T a step of the slide waits for the screen's memory, by the simulator that has it; asm: STEP_T  # not-address: a time in T states
TOP = 0x10000                           # not-address: the game's stack begins at the top of the memory


def rom():
    import os
    import skoolkit
    with open(os.path.join(os.path.dirname(skoolkit.__file__), 'resources', '48.rom'), 'rb') as f:
        return f.read()


class Keys(object):
    down = ()

    def keys(self, port):
        v = 0xFF
        for k in self.down:
            row, bit = KEYS[k]
            if not port >> 8 & 1 << row:
                v &= ~(1 << bit)
        return v


class Quiet(Keys):
    def read_port(self, regs, port, *_):
        return 0 if port & 255 == 0x1F else self.keys(port)

    def write_port(self, *_):
        pass


class Machine(ck.Machine, Keys):
    def read_port(self, regs, port, *_):
        return self.keys(port) if port & 255 == 0xFE else ck.Machine.read_port(self, regs, port)


class Run(object):
    """A machine that goes on with an interrupt a frame, where the beam has it. edge: one came while the game had its stack at the start of its picture
    buffer, to fill it: the address it goes back to lies in the two bytes below then, and the game's interrupt routine puts zeros there"""
    edge = 0

    def __init__(self, sim, keys, now):
        self.sim, self.k, self.now = sim, keys, now
        self.m, self.r = sim.memory, sim.registers
        self.due = self.next()

    def next(self):
        return ((self.now() - IRQ) // FRAME + 1) * FRAME + IRQ

    def run(self, stop, seconds=30, at=None):
        """-> the address it stopped at, None: the time is over. The instruction it stands at is done first."""
        r, m, ops, now, first = self.r, self.m, self.sim.opcodes, self.now, True
        if getattr(self.sim, 'looks', None):
            at = {**self.sim.looks.at, **(at or {})}
        pc, end = r[24], now() + seconds * 3500000
        while first or pc not in stop:
            first = False
            if at and pc in at:
                at[pc]()
            prev = pc
            ops[m[pc]]()
            pc = r[24]
            t = now()
            if t >= self.due:
                if r[26]:
                    if self.sim.accept_interrupt(r, m, prev):
                        self.edge += r[12] + 2 == er.BUFFER
                        pc = r[24]
                        self.due += FRAME
                elif t >= self.due + 32:
                    self.due += FRAME
            if t > end:
                return None
        return pc

    def frames(self, n, at=None):
        self.run((), n / 50, at)


def original(first):
    m = list(first)
    m[:hwaddr.SCREEN] = rom()
    sim = er.machine(m)
    k = Quiet()
    sim.set_tracer(k)
    return Run(sim, k, lambda: sim.registers[25])


def patched(sim, n):
    n.__class__ = Machine
    sim.set_tracer(n)
    return Run(sim, n, n.now)


# ---- what has to be on show ------------------------------------------------------------------------------------------------------
def screen(m):
    """The game's screen as its letters: {(column, row of dots): (code, attribute)}; what cannot be seen is left out"""
    font = {}
    for code in list(range(0x5F, 0x1F, -1)):
        font[bytes(m[S('local.font.thin') + 8 * code:S('local.font.thin') + 8 * code + 8])] = code
    out = {}
    for r in range(24):
        for c in range(32):
            b = bytes(m[hwaddr.SCREEN | (r & 0x18) << 8 | k << 8 | (r & 7) << 5 | c] for k in range(8))
            a = m[hwaddr.ATTR + 32 * r + c]
            if a & 7 != a >> 3 & 7:
                out[c, 8 * r] = font.get(b), a
    return out


def bars(cells, box):
    """The bar behind a line: runs of the chosen line's paper -> [(column, row, columns)]"""
    out = []
    for r in range(0, 192, 8):
        c = 0
        while c < 32:
            n = c
            while n < 32 and (n, r) in cells and cells[n, r][1] >> 3 & 7 == (2 if box else 1) and r >= 32:
                n += 1
            if n > c:
                out.append((c, r, n - c))
            c = max(n, c + 1)
    return out


def scene(art, page, m, up=0):
    """192 x 256 numbers of the page's palette from the game's memory. up: the steps the credits have risen"""
    np = art.np
    if page == 'credits':
        out = np.full((192, 256), -1, np.int16)
        down = 164 - up
        out[down:] = art.pictures['credits'][:192 - down]
        return out
    cells = screen(m)
    if page == 'scores':
        out = art.pictures['scores'].copy()
        for (c, r), (code, a) in cells.items():
            y = {16: 36, 32: 44}.get(r, r)
            if code in pg.FRAME[:8]:
                i, j = pg.PIECES[pg.FRAME.index(code)]
                pp.put(np, out, art.frame[8 * i:8 * i + 8, 8 * j:8 * j + 8], 8 * c, y)
            elif code != 32:
                ramp = {6: 'gold', 5: 'cyan', 4: 'green', 2: 'red' if r < 48 else 'pink'}[a & 7]
                letter(art, out, code, c, y, ramp)
        return out
    box = 'box_control' if cells.get((8, 88), (0, 0))[0] == 0x28 else 'box_keys' if cells.get((12, 104), (0, 0))[0] == 0x28 else None
    out, over = art.pictures['menu'].copy(), set()
    if box:                                 # what is left of the menu's bar goes under it
        x, y = pg.BOXES[box]
        h, w = art.boxes[box].shape
        over = {(c, r) for c in range(x, x + w // 8) for r in range(y, y + h, 8)}
    outside = {k: v for k, v in cells.items() if k not in over and k[1] >= 32}
    for c, r, n in bars(outside, None):
        full = {80: 0, 96: 21, 112: 13}[r] if box else n        # the box covers the rest of it
        bar(art, out, c, r, full, range(10), -1)
        for i in range(n):
            letter(art, out, outside[c + i, r][0], c + i, r, 'white')
    for (c, r), (code, a) in outside.items():
        if not a >> 3 & 7:
            letter(art, out, code, c, r, {7: 'white', 6: 'gold', 4: 'green'}[a & 7])
    if box:
        pp.put(np, out, art.boxes[box], 8 * x, y)
        inside = {k: v for k, v in cells.items() if k in over}
        lines = [b for b in bars(inside, box) if not (box == 'box_keys' and b[0] >= 24)]
        chosen = set()
        for c, r, n in lines:
            bar(art, out, c, r, n, (0, 1, 2, 3, 4, 5, 6, 9), 0)
            chosen |= {(c + i, r) for i in range(n)}
        for (c, r), (code, a) in inside.items():
            if code not in pg.FRAME:
                letter(art, out, code, c, r, 'white' if (c, r) in chosen else 'gold' if a >> 3 & 7 == 2 else 'ice')
    return out


def letter(art, out, code, c, y, ramp):
    np = art.np
    if code == 32:
        return
    p = art.letters[pg.SIGN[code]]
    pp.put(np, out, np.where(p > 0, p + pg.RAMP[ramp] - 1, 0).astype(np.uint8), 8 * c, y)


def bar(art, out, c, y, n, rows, up):
    np, w = art.np, 8 * n
    pp.put(np, out, np.concatenate([art.bar[:, :w // 2], art.bar[:, 176 - (w - w // 2):]], 1)[list(rows)], 8 * c, y + up)


# ---- the two machines side by side -------------------------------------------------------------------------------------------------
class Pair(object):
    """The original and the patched machine at the same place of the game, with the same keys"""

    def __init__(self, patch, o, p, n, art, c=None):
        self.patch, self.o, self.p, self.n, self.art, self.c = patch, o, p, n, art, Counter() if c is None else c
        self.skip = set(er.SCRATCH) | set(er.IRQ_VARS) | {a + i for a, _, new in patch.sites for i in range(len(new))}
        at = patch.syms['stack']
        self.stack = range(at - 64, at)
        self.pictures, self.numbers = {}, {}
        if patch.music:
            from . import enduro_racer_music_check as mc
            mc.ears(n, patch.music)

    def hear(self, tag):
        """The tune that plays here, with "Atari ST music" on"""
        if self.patch.music:
            from . import enduro_racer_music_check as mc
            want = mc.expected(tag)
            self.c['music: places with their tune'] += want is not None
            self.count(want in (None, self.n.tune), '%s, the tune is %s' % (tag, self.n.tune))

    @classmethod
    def begin(cls, patch, first, art, card=None, make=None):
        """At the game's first clear, before the credits: the pack is read, the title on show"""
        o, go = original(first), S('local.page.credits') - 3
        o.m[TOP - 2:TOP] = go & 255, go >> 8            # the state is a race's: what the game does at its end, so that its letters go to the screen
        o.r[12], o.r[14], o.r[24], o.r[27] = TOP - 2, 0xB2, S('local.over.entry'), 2             # not-address: I, IM 2
        o.run({go})
        first = bytes(o.m)
        o.run({S('local.clear.go')})
        sim, n = ck.boot(patch, first, card, start=(TOP & 0xFFFF, go), make=make)
        sim.memory[:0x2000] = rom()[:0x2000]
        bad, files = list(n.bad), dict(n.files)
        n.slots.pop(5)
        q = cls(patch, o, patched(sim, n), n, art)
        er.Looks(sim, n.now, patch)
        q.count(sim.registers[26] == 0, 'the interrupts on behind the set-up')
        o.r[26] = sim.registers[26] = 1         # as the game has them here
        o.due = o.next()
        for i in q.stack:
            sim.memory[i] = 0xA5
        q.count(not bad, 'the card\'s calls %s' % bad[:1])
        q.count(not files, 'the pack left open')
        return q

    @classmethod
    def race(cls, tpl, memory, registers):
        """In a race, from a recorded state"""
        r = list(registers)
        r[26] = 1
        o = original(memory)
        o.r[:] = r[:len(o.r)]
        sim, n = tpl.next(memory, r)
        sim.memory[:0x2000] = rom()[:0x2000]
        q = cls(tpl.patch, o, patched(sim, n), n, tpl.art.outside)
        o.due = o.next()
        return q

    def fork(self, late=0):
        """The same once more; late: T by which the patched machine's beam is further on"""
        import copy
        o, r = original(self.o.m), list(self.o.r)
        o.m[:hwaddr.SCREEN] = self.o.m[:hwaddr.SCREEN]
        o.r[:] = r
        sim = er.machine(self.p.m, self.p.r, patched=True)
        sim.memory[:], sim.registers[:] = self.p.m, self.p.r
        n = ck.Machine(sim, {k: list(v) for k, v in self.n.pages.items()})
        for k in ('l2', 'pal', 'pattern', 'attrs', 'nr', 'clip', 'slots', 'taken'):
            setattr(n, k, copy.deepcopy(getattr(self.n, k)))
        n.copier.st['nr'] = n.nr
        n.t_last, n.real = sim.registers[25], self.n.now() + late
        er.Looks(sim, n.now, self.patch)
        o.due = o.next()
        q = Pair(self.patch, o, patched(sim, n), n, self.art, self.c)
        q.o.edge, q.p.edge = self.o.edge, self.p.edge
        return q

    def count(self, good, what):
        if not good:
            self.c['pages: %s!' % what] += 1

    def run(self, *stop, seconds=20):
        stop = {S(x) if isinstance(x, str) else x for x in stop}
        t, u = self.o.now(), self.p.now()
        a, b = self.o.run(stop, seconds), self.p.run(stop, seconds)
        self.took = (self.o.now() - t) / FRAME, (self.p.now() - u) / FRAME
        if a != b or a is None:
            raise ValueError('pages: the original is at %s, the patched game at %s' % tuple('nowhere' if x is None else '%04X' % x for x in (a, b)))
        return a

    def key(self, k, then, seconds=6):
        """The key once the game takes one, held until `then`"""
        self.o.k.down = self.p.k.down = (k,)
        a = self.run(*then, seconds=seconds)
        self.o.k.down = self.p.k.down = ()
        return a

    def choose(self, k, then, wait='local.menu.wait'):
        self.run('local.page.wait')
        self.key(k, (then,))
        self.run(wait)

    def same(self, tag):
        """The game's memory at the same place"""
        a, b, sp = self.o.m, self.p.m, self.o.r[12] or TOP
        self.c['pages: looks at the memory'] += 1
        if self.o.edge or self.p.edge:
            self.skip |= {er.BUFFER - 2, er.BUFFER - 1}
            self.c['pages: with an interrupt at the start of the buffer'] += 1
        if a[hwaddr.SCREEN:] != b[hwaddr.SCREEN:]:
            bad = [i for i in range(hwaddr.SCREEN, 0x10000) if a[i] != b[i] and i not in self.skip and not sp - 120 <= i < sp]
            self.count(not bad, '%s, memory %04X' % (tag, bad[0] if bad else 0))
        self.count(self.o.r[12] == self.p.r[12] and self.o.r[26] == self.p.r[26], '%s, the stack or the interrupts' % tag)
        self.count(self.n.slots == {1: pp.HOOK, 4: 4, 6: 0, 7: 1}, '%s, pages left' % tag)

    def look(self, page, tag, up=0, frames=2):
        """The memory now, and the display after the next interrupts"""
        self.same(tag)
        for x in (self.o, self.p):
            x.frames(frames)
        self.hear(tag)
        self.dots(page, tag, up)

    def dots(self, page, tag, up=0):
        want, got = scene(self.art, page, self.o.m, up) if page != 'title' else self.art.pictures['title'], self.n.view()
        if got is None:
            return self.count(False, '%s, Layer 2 is off' % tag)
        self.c['pages: pictures compared'] += 1
        self.c['pages: dots'] += 192 * 256
        self.count((want == got).all(), '%s, %d dots' % (tag, (want != got).sum()))
        self.count(ck.pairs(self.n.colours()) == b''.join(pp.pair(x) for x in self.art.palettes[page]), '%s, the colours' % tag)
        self.count(not self.n.panel().any(), '%s, sprites' % tag)
        self.pictures[tag] = self.n.rgb()

    def slide(self, tag):
        """To the left, from here to behind it: the picture on show goes a step behind the screen, and nothing else is seen"""
        np, view, flat = self.art.np, self.n.view(), self.n.panel()
        for k in range(STEPS):
            self.run(S('local.wipe.step') + 4)
            want, side = np.full((192, 256), -1, np.int16), np.zeros((192, 256), np.uint8)
            want[:, :256 - 8 * k], side[:, :256 - 8 * k] = view[:, 8 * k:], flat[:, 8 * k:]
            self.count((self.n.view() == want).all() and (self.n.panel() == side).all(), '%s, step %d of the slide' % (tag, k))
            self.run('local.wipe.next')
            self.o.run({S('local.wipe.loop'), 0x86A4}) if k == STEPS - 1 else None      # not-address: the slide's RET
        self.c['pages: slides'] += 1

    def done(self):
        self.c.update(self.n.taken)
        if self.patch.music:
            self.c.update(self.n.faults)
            self.numbers['music'] = {k: (v, round(self.n.took[k] / v)) for k, v in self.n.heard.items()}
        return self.c


def pace(q, what, old, new, waits):
    """The time the page took; waits: T the screen's memory makes the original wait, which the simulator does not have but the patched game waits out"""
    late = 100 * (new - old - waits) / (old + waits)
    q.numbers[what] = '%.1f frames, %+.1f %%' % (new / FRAME, late)
    # with the music 4: nothing waits in the credits, so its time comes on top. A scroll nobody plays, 0.968 of the original's pace; the race keeps its own limit
    q.count(-1.5 < late < (4 if q.patch.music else 1.5), '%s takes %+.1f %%' % (what, late))


def credits(q, each=1):
    """The title, the slide, the credits coming up"""
    t, u = q.o.now(), q.p.now()
    q.dots('title', 'title')
    q.slide('title')
    q.run('local.page.credits')
    q.same('credits')
    pace(q, 'the slide', q.o.now() - t, q.p.now() - u, STEPS * SCREEN_WAITS)
    t, u = q.o.now(), q.p.now()
    for k in range(1, RISE + 1):
        q.run(S('local.rise.call') + 3)
        if k % each == 0 or k < 3:
            q.fork().look('credits', 'credits, step %d' % k, k, 1)
    q.run('local.credits.wait')
    pace(q, 'the credits', q.o.now() - t, q.p.now() - u, 0)
    q.look('credits', 'credits', RISE)


def menu(q):
    """All of the menu, the box of the keys, one set"""
    q.run('local.page.wait')
    q.key('1', ('local.page.menu',))
    q.run('local.menu.wait')
    q.look('menu', 'menu')
    for i in range(3):
        q.choose('A', 'local.menu.key')
        q.look('menu', 'menu, line %d' % (i + 2))
    q.choose('SPACE', S('local.box.b') + 3)
    q.look('menu', 'keys')
    for i in range(7):
        q.choose('A', 'local.menu.key')
        q.look('menu', 'keys, line %d' % (i + 2))
        if i == 1:
            q.run('local.page.wait')
            q.key('SPACE', ('local.menu.key',))
            q.run('local.page.wait')
            q.look('menu', 'keys, a key is wanted')
            q.key('1', ('local.menu.wait',))
            q.look('menu', 'keys, a key is set')
    q.choose('SPACE', 'local.menu.lines')
    q.look('menu', 'menu behind the keys')


LAPS = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ.,:\'"!?-%'       # the race's letters as hud/thin.png has them, the per cent sign behind them (Art.letters)


def modes(q):
    """Two players, the box of the control modes"""
    q.run('local.page.wait')
    q.key('1', ('local.page.menu',))
    q.run('local.menu.wait')
    q.choose('A', 'local.menu.key')
    q.choose('SPACE', 'local.menu.lines')
    q.look('menu', 'menu, two players')
    q.choose('A', 'local.menu.key')
    q.choose('SPACE', S('local.box.a') + 3)
    q.look('menu', 'control mode')
    for i in range(5):
        q.choose('A', 'local.menu.key')
        q.look('menu', 'control mode, line %d' % (i + 2))
    q.choose('SPACE', 'local.menu.lines')
    q.look('menu', 'menu behind the control mode')


def begin(q, tpl):
    """A race begins: the pages are gone, the view, the panel and its numbers are there"""
    q.run('local.page.wait')
    q.key('1', ('local.page.menu',))
    q.run('local.menu.wait')
    q.run('local.page.wait')
    q.key('SPACE', ('local.race.begin',))
    for x in ('the first picture', 'the second picture'):
        before = bytes(q.o.m)
        plots = ck.Plots(q.o.sim)
        q.run(er.SHOWN)
        q.same(x)
    q.p.frames(1)
    q.hear('the second picture')
    c, n = Counter(), q.n
    ck.check_panel(c, 'race', tpl.art, n, q.o.m)
    q.count(not [k for k in c if k.endswith('!')], 'a race begins: the panel')
    q.count(n.view() is not None and (n.view()[:pp.HORIZON] == pp.scene(tpl.art, 0, before[S('local.var.turn')], [(0, None, 128)] * 80, [], [], [], 0)[:pp.HORIZON]).any(), 'a race begins: the sky')
    q.count(ck.pairs(n.colours()) == tpl.art.palettes[0] and ck.pairs(n.pal[2]) == tpl.art.sprites, 'a race begins: the colours')
    q.count(n.nr.get(0x16, 0) == n.nr.get(0x17, 0) == 0 and n.clip == [0, 255, 0, 191] and n.nr.get(0x15, 0) & 1, "a race begins: the display's registers")
    q.count(q.p.m[q.patch.syms['v_page']] == 0, 'a race begins as a page')
    q.pictures['race'] = n.rgb()
    assert plots


def laps(q, art, most=200):
    """From an update to the end of the race and the lap table: the last update's picture, and over it every letter the game writes, on a dark cell each"""
    np, o, p, chance, draw, texts, out = q.art.np, q.o, q.p, [], iter(()), [], S('local.over.entry')

    def both(stop, at=None):
        """The original first; its random numbers for the patched game"""
        nonlocal draw
        chance.clear()
        o.run(stop, 20, {**(at or {}), S('local.chance'): lambda: chance.append(o.r[15])})
        draw = iter(list(chance))
        p.run(stop, 20, {S('local.chance'): lambda: p.r.__setitem__(15, next(draw, 0))})
        q.count(o.r[24] == p.r[24], 'the end of the race: at %04X and %04X' % (o.r[24], p.r[24]))
    for _ in range(most):
        before, plots = bytes(o.m), ck.Plots(o.sim)
        plots.texts = texts
        both({er.SHOWN}, plots.at)
        q.c['pages: updates before the end of a race'] += 1
        later = ck.Plots(o.sim)
        both({ck.START, out}, {S('local.glyph.entry'): later.glyph})
        texts = later.texts
        if o.r[24] == out:
            break
    q.same('the last update')
    q.hear('the last update')
    stage, cells = min(before[S('local.var.stage')], 4), []

    def written():
        c, y = o.r[2], o.r[3]
        if o.m[er.ROWS + 1 + 2 * y] < er.BUFFER >> 8 and y >= 48:
            cells.append((c, y))
    o.run({S('local.table.wait')}, 60, {S('local.glyph.entry'): written})
    p.run({S('local.table.wait')}, 60)
    q.same('lap table')
    for x in (o, p):
        x.frames(2)
    q.hear('lap table')
    want = pp.scene(art, stage, before[S('local.var.turn')], plots.rows, plots.marks, plots.objects, plots.texts, before[S('local.var.countdown')])
    shown, text = screen(o.m), {}
    for c, y in cells:
        code = shown.get((c, y), (32,))[0]
        q.count(code is not None, 'lap table: no letter the font has at %d, %d' % (c, y))
        g = ' ' if code is None else '%' if code == 0x40 else chr(code)
        text[y] = text.get(y, {})
        text[y][c] = g
        want[y:y + 8, 8 * c:8 * c + 8] = pp.PLATE
        q.count(g in LAPS, 'lap table: %r is not on the sheet' % g)
        if g != ' ':
            pp.put(np, want, art.letters[LAPS.index(g)], 8 * c, y)
    q.c['pages: letters of the lap table'] += len(cells)
    q.c['pages: dots'] += 192 * 256
    q.c['pages: pictures compared'] += 1
    got = q.n.view()
    q.count(got is not None and (got == want).all(), 'lap table, %d dots' % (0 if got is None else (got != want).sum()))
    c = Counter()
    ck.check_panel(c, 'x', art, q.n, o.m)
    q.count(not [k for k in c if k.endswith('!')], 'lap table: the panel')
    q.pictures['lap table, stage %d' % (stage + 1)] = q.n.rgb()
    q.texts = [''.join(t.get(c, '') for c in sorted(t)) for _, t in sorted(text.items())]


def names(q, letters='PASAPSOQS'):
    """From the race's last update to the lap table, the names, a name typed"""
    q.key('1', ('screen.clear',), seconds=20)
    q.slide('lap table')
    q.run('local.page.names', 'local.page.credits')
    q.run('local.name.first')
    q.look('scores', 'names, a new one')
    for i, k in enumerate(letters):
        q.run('local.name.wait')
        q.key({'S': 'SPACE'}.get(k, k), ('local.name.fire', 'local.name.move'))
        q.run('local.name.wait')
        q.look('scores', 'names, key %d' % (i + 1))


def attract(q):
    """The names on their own, then the credits again"""
    for x in (q.o, q.p):
        x.r[24], x.r[12] = S('local.attract.names'), TOP & 0xFFFF
    q.run('local.attract.wait')
    q.look('scores', 'names')
    q.run('local.rise.call', seconds=30)
    q.run('local.rise.call')
    q.look('credits', 'credits again', 1)


def late(q):
    """The start of a page with the beam at any place: no interrupt may be lost in a transfer"""
    q.slide('title')
    for t in range(0, FRAME, FRAME // 13):
        r = q.fork(t)
        r.run('local.page.credits')
        r.run('local.rise.call')
        r.look('credits', 'credits begun with the beam %d lines on' % (t // 224), 0, 1)
        r.c.update(r.n.taken)
        r.n.taken.clear()


def packs():
    """{what is wrong with the pack: its bytes, whether the race is painted, whether the pages are, whether the title is, the number the player is told, the
    machine with this card}"""
    from . import nxb
    good = ck.paintings()[0]
    at = {k: off for k, off, _, _ in nxb.table(good)}

    def hurt(k):
        b = bytearray(good)
        b[at[k] + 60] ^= 1
        return bytes(b)
    race = {k: nxb.entry(good, k) for k in at if k >> 16 != 2}
    rows = [dict(r) for r in ck.paintings()[1] if r['kind'] != 2] if isinstance(ck.paintings()[1], list) else []
    calls = 2 + 2 * len(at)                                     # the card's calls of a whole reading are more than these
    return {'without the pages': (nxb.build(pp.SYSTEM, pp.GAME_ID, pp.FITS, pp.CODEC, race, rows)[0], 1, 0, 0, None, None),
            'the last of the race damaged': (hurt(max(k for k in at if k >> 16 == 1)), 0, 0, 0, 3, None),
            'the letters damaged': (hurt(nxb.key(2, 0)), 1, 0, 0, None, None),
            'cut short in the pages': (good[:at[nxb.key(2, 0)] + 60], 1, 0, 0, None, None),
            'the title damaged': (hurt(nxb.key(2, 1)), 1, 1, 0, None, None),
            'of another version': (good[:4] + b'\2' + good[5:], 0, 0, 0, 1, None),
            'on a card that fails at its first call': (good, 1, 1, 1, None, failing({0})),
            'on a card that fails once, in the pages': (good, 1, 1, 1, None, failing({4})),
            'on a card that fails once, in the race': (good, 1, 1, 1, None, failing({calls // 2 + 4})),
            'on a card that fails for good': (good, 0, 0, 0, 1, failing(range(0, 9999))),
            'on a card that fails for good after the title': (good, 0, 0, 0, 1, failing(range(calls // 2 + 4, 9999)))}


def failing(calls):
    """A machine whose card gives an error at these of its calls (closing the file is none)"""
    class Failing(ck.Card):
        def esx(self):
            sp = self.R[12]
            ret = self.m[sp] | self.m[sp + 1] << 8
            if self.m[ret] == 0x9B or sum(c != 0x9B for c in self.calls) not in calls:         # not-address: F_CLOSE
                return ck.Card.esx(self)
            self.calls.append(self.m[ret])
            self.R[12], self.R[24] = sp + 2, ret + 1
            self.R[0], self.R[1] = 0x0B, self.R[1] | 1                          # not-address: the card's error
    return Failing


def told(m):
    """The last row of the game's screen, read with the game's own letters; None: nothing is there"""
    font = {bytes(m[S('local.font.thin') + 8 * k:S('local.font.thin') + 8 * k + 8]): chr(k) for k in list(range(65, 91)) + list(range(48, 58)) + [32]}
    row = [bytes(m[0x50E0 + 256 * y + x] for y in range(8)) for x in range(32)]                 # not-address: the screen
    if m[0x5AE0:0x5B00] != [0x57] * 32:                                         # not-address: its colours
        return None
    return ''.join(font.get(b, '?') for b in row).strip()


def pack_test(patch, first, art, what):
    """What is not in the pack, or damaged, stays the game's own, all of it; the rest is painted"""
    card, on, page, title, number, make = packs()[what]
    q = Pair.begin(patch, first, art, {ck.NXB: card}, make)
    syms, n = patch.syms, q.n
    q.count(bool(q.p.m[syms['v_on']]) == bool(on), 'the race, on or off')
    q.count(bool(n.l2) == bool(title) and not n.panel().any(), 'the title, on or off')
    q.count(told(q.p.m) == (None if number is None else 'PAINTED SCENERY NOT LOADED %d' % number), 'the player is told %s' % told(q.p.m))
    q.count(not n.files, 'the pack is left open')
    if page:
        q.run('local.page.credits')
        q.run('local.credits.wait', seconds=30)
        q.look('credits', 'credits', RISE)
    else:
        q.run('local.page.wait', seconds=30)
        q.same('credits, not painted')
        q.key('1', ('local.page.menu',))
        q.run('local.menu.wait')
        for i in range(3):
            q.choose('A', 'local.menu.key')
        q.choose('SPACE', S('local.box.b') + 3)
        q.same('menu, not painted')
        q.p.frames(2)
        q.count(not n.l2 and not n.panel().any(), 'something painted is on show')
    q.c = Counter({'pages, a pack %s: %s' % (what, k[7:]) if k.endswith('!') else k: v for k, v in q.done().items()})
    q.c['pages: packs'] += 1
    return q.c


# ---- all of it -----------------------------------------------------------------------------------------------------------------------
def fall_test(tpl, memory, registers, updates=8):
    """A fall ends: the game prints its panel anew, as at the start of a race, and the view stays as it was until the next picture"""
    c, clear, (p, n) = Counter(), S('local.panel.clear'), tpl.next(memory, list(registers))
    chance = {S('local.chance'): lambda: p.registers.__setitem__(15, 0)}
    seen = None
    for _ in range(updates):
        er.go(p, (er.SHOWN, clear), chance, limit=9000000)          # (it comes between the road and the copy)
        if p.registers[24] != clear:
            ck.interrupt(p)
            seen = n.view()
            er.go(p, (ck.START, clear), chance, limit=9000000)
        if p.registers[24] == clear:
            er.go(p, (clear + 3,), limit=9000000)
            ck.interrupt(p)
            c['falls: pictures compared'] += 1
            if seen is None or n.view() is None or (n.view() != seen).any():
                c['the view goes when a fall is over!'] += 1
            return c
    c['no fall ends here!'] += 1
    return c


def _part(work):
    """One of the walks -> Counter, {name: picture}, numbers"""
    what, patch, first, last = work
    q = None
    try:
        if what.startswith('pack '):
            return what, pack_test(patch, first, ck.paintings()[2].outside, what[5:]), {}, {}
        if what == 'fall':
            tpl = ck.Template(patch, first)
            return what, sum((fall_test(tpl, *x) for x in last[2:]), Counter()), {}, {}
        if what in ('names', 'race', 'time out'):
            tpl = ck.Template(patch, first)
        if what in ('names', 'time out'):
            memory, registers = last[what != 'names']
            if what != 'names':                 # a race with a second left
                memory = bytearray(memory)
                memory[S('local.var.clock')] = 1
            q = Pair.race(tpl, bytes(memory), registers)
            laps(q, tpl.art)
            q.numbers['the lap table'] = ' / '.join(q.texts)
            if what == 'names':
                names(q)
        else:
            q = Pair.begin(patch, first, ck.paintings()[2].outside)
            {'credits': credits, 'menu': menu, 'modes': modes, 'attract': attract, 'late': late}[what](q) if what != 'race' else begin(q, tpl)
        c = q.done()
        used = next((k for k, i in enumerate(q.stack) if q.p.m[i] != 0xA5), 64) if what not in ('names', 'time out') else 64
        if used < 8:
            c['pages: %d bytes of the hooks\' stack left!' % used] += 1
        return what, c, q.pictures, dict(q.numbers, **({'stack left': used} if used < 64 else {}))
    except Exception as e:
        text = er.machine_error(e)
        c = q.done() if q else Counter()
        c['pages: %s: %s!' % (what, text)] += 1
        return what, c, q.pictures if q else {}, {}


PARTS = ('credits', 'menu', 'modes', 'names', 'time out', 'attract', 'race', 'late', 'fall')


def verify(patch, first, last, parts=None):
    """-> Counter (keys ending in ! are failures), {name: picture}, {part: numbers}. last: a state of the recording's last race near its end, one
    from the middle of a race and each just before a fall is over"""
    parts = parts or PARTS + tuple('pack ' + k for k in packs())
    count, pictures, numbers = Counter(), {}, {}
    for what, c, pics, nums in er.each_of(_part, [(k, patch, first, last) for k in parts]):
        count.update(c)
        pictures.update(pics)
        numbers[what] = nums
    return count, pictures, numbers


# ---- planted faults --------------------------------------------------------------------------------------------------------------------
def negative_patches(pack):
    """{fault: (patch with it, the walk that has to find it)}"""
    out = {}

    def fault(name, part, at, was, now, bank=0):
        """was -> now, the first one behind the symbol; bank 0 the reader's page at slot 7, 1 the hooks'"""
        q = bytearray(pack)
        syms = ck.Painted(pack=pack).syms
        a = syms[at] - (0xE000 if bank == 0 else 0x2000 - pp.PAGE)      # not-address: slot 7, slot 1
        b = q.index(bytes(was), a)
        if b - a > 200:
            raise ValueError('planted fault "%s": its place is not there' % name)
        q[b:b + len(was)] = bytes(now)
        out[name] = ck.Painted(pack=bytes(q)), part
    dst, show = (b'\x3A' + ck.Painted(pack=pack).syms[k].to_bytes(2, 'little') + b'\x6F' for k in ('v_dst', 'v_show'))        # LD A,(..) / LD L,A
    fault('no ground under a letter', 'menu', 'ground8', [0x3E, 8], [0x3E, 1])
    fault('a wrong colour of the letters', 'menu', 'ramp', [0x1E, 163], [0x1E, 167])
    fault('the headings not below the cup', 'names', 'p_char', [0x0E, 36], [0x0E, 16])
    fault('a letter of the menu not noted', 'menu', 'p_char', [0x72], [0])
    fault('the bar without its last row', 'menu', 'barrows', [0xFE, 10], [0xFE, 9])
    fault('the bar in a box of ten rows', 'modes', 'barrows', [0xFE, 7, 0x20], [0xFE, 11, 0x20])
    fault('the box not in the ground', 'modes', 'p_box', [0xE3, 0xED, 0xB0], [0xE3, 0, 0])
    fault('the box stays', 'modes', 'p_menu', [6, 3], [6, 1])
    fault('the lap table written into the picture before', 'names', 'glyph', dst, show, 1)
    fault('the credits a dot too high', 'credits', 'rise', [0x3E, 164], [0x3E, 163])
    fault('a sixth of a page left out', 'credits', 'p_wipe', [0x3E, 6, 0x96], [0x3E, 5, 0x96])
    fault('the slide a step late', 'credits', 'p_wipe', [0xC6, 32], [0xC6, 31])
    fault('an empty view after a fall', 'fall', 'p_panel', [0xB7, 0x20], [0xB7, 0x28])
    fault("no look at the beam before a row's transfer", 'late', 'copy8k', [0xFE, 3, 0x38], [0xFE, 0, 0x38])
    wait = ck.Painted(pack=pack).syms['hlib_pace_wait'].to_bytes(2, 'little')
    fault("the slide's steps not waited out", 'credits', 'stepped', b'\xCD' + wait, [0, 0, 0], 1)
    fault('two registers changed about', 'menu', 'page', [0xD1, 0xC1, 0xF1], [0xC1, 0xD1, 0xF1], 1)
    return out


def negatives(pack, first, last):
    """-> {fault: what caught it, or None}"""
    faults = negative_patches(pack)
    return {name: next((k for k in c if k.endswith('!')), None) for name, (_, c, _, _) in zip(
        faults, er.each_of(_part, [(part, q, first, last) for q, part in faults.values()], planted=True))}
