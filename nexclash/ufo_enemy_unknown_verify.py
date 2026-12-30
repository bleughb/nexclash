"""UFO: Enemy Unknown: every hook beside the original (nexclash/ufo_enemy_unknown.py; games/ufo_enemy_unknown.md).

The original plays the recording (designsim.walk). At each place the build changes, a Next (bankednext) gets the game's memory and registers,
runs the build's code to where the original goes on, and is compared: every register with R, 48 KB of memory, the slots, the speed, the
picture on Layer 2 dot by dot. What the picture must be comes from `Twin`: the order in which the ORIGINAL draws (which figure's mask covers a
dot last, which tile takes it away again), never from the build.
"""
import collections

import numpy as np

from . import bankednext, designsim, hooklib, hwaddr, lookcheck
from . import ufo_enemy_unknown as U

S, CLEAR, PAGE = U.S, U.CLEAR, U.PAGE
FAST = 6.5                                      # 28 MHz over 3.5 with the memory's waits, the slower core's
LINE_T, LINES = 228, 311                        # not-address: a 128K's line and frame
STACK_MAX = 60                                  # not-address: bytes below the game's SP nothing lives in
STACK = 0x1100                                  # not-address: end of the hooks' own page that holds code and their stack
REGS = 'A F B C D E H L IXh IXl IYh IYl SP SP2 I R xA xF xB xC xD xE xH xL'.split()
NOT_KEPT = 13                                   # the simulator's own second stack pointer: not a register of the Z80
CMP = U.CMP
PASS = S('battle.pass')
PLAIN_COPY = (S('filled.message'), S('filled.other'))      # return addresses of a view copy that shows no figures: messages over the view
WIDE_FIRST, SMALL_FIRST = 0x4400, 0x4605        # not-address: offsets in the view buffer's bank: the first piece of a copy
WINDOW = {'copy.wide': (8, 136, 16, 240), 'copy.small': (24, 120, 40, 216)}      # not-address: lines and dots of the screen
OFF = ('scan.start', 'layer2.off', 'box.pause', 'box.leave')


def rest(name):
    """Where the original goes on behind a hook"""
    if 'local.exit.' + name in U.T.sites:
        return S('exit.' + name)
    return {'box.pause': S('page.view'), 'box.leave': S('box.clear')}.get(name) or S(name) + 3             # behind the instruction replaced


class Twin:
    """What the Layer 2 picture must be, from what the original draws: `own` = the figure dot on top at each dot of its view buffer"""

    def __init__(self, outline=False):
        self.outline = outline
        self.own, self.figs = np.zeros(0x10000, np.int16), []
        self.picture, self.kept, self.window, self.frames = np.full((192, 256), CLEAR, np.uint8), None, None, 0      # not-address: size of a screen
        self.kinds = {(b, a): k for b, a, k in U.pictures()}
        self.first_piece = False
        self.shift = {S('figure.shift%d' % n): n for n in (0, 2, 4, 6)}

    def event(self, name, m):
        """-> False: a figure whose picture is not known"""
        if name == 'view.restore':
            self.own[:], self.figs = 0, []
        elif name == 'figure.plot':
            de, hl = m.reg('de'), m.peekw(m.reg('sp'))
            kind = self.kinds.get((m.out7ffd & 7, de))
            if kind is None:
                return False
            sh = self.shift[m.peekw(S('figure.call'))]
            d = np.array([m.peek(de + i) for i in range(96)], np.uint8).reshape(24, 4)                     # not-address: a picture's bytes
            mask, ink = np.unpackbits(d[:, 0::2], axis=1), np.unpackbits(d[:, 1::2], axis=1)
            self.figs.append(kind)
            dots = np.zeros((26, 18), np.uint8)                                                           # not-address: one dot of margin round it
            dots[1:25, 1:17] = np.where(mask, np.where(ink, U.INSIDE, U.BODY), 0)                          # not-address: dots of it
            if self.outline:
                full, near = dots > 0, np.zeros(dots.shape, bool)
                near[1:] |= full[:-1]
                near[:-1] |= full[1:]
                near[:, 1:] |= full[:, :-1]
                near[:, :-1] |= full[:, 1:]
                dots[near & ~full] = U.LINE
            for r in range(26):                                                                          # not-address: lines of it
                a = (hl - 0x4000) * 8 + (r - 1) * 256 + sh - 1                                             # not-address: dots of it
                self.own[a:a + 18] = np.where(dots[r], 16 + 16 * kind + dots[r], self.own[a:a + 18])       # not-address: dots of it
        elif name.startswith('tile'):
            de, hl, rows = m.reg('de'), m.reg('hl'), m.reg('b') or 256                                     # not-address: a counted loop
            first, wide = {'tile.full': (0, 2), 'tile.left': (0, 1), 'tile.right': (2, 1)}[name]
            for r in range(rows):
                for q in range(wide):
                    x = m.peek(de + 4 * r + first + 2 * q) | m.peek(de + 4 * r + first + 2 * q + 1)
                    if x:
                        a = (hl - 0x4000 + 32 * r + q) * 8                                                 # not-address: dots of it
                        self.own[a:a + 8][np.unpackbits(np.uint8([x])) == 1] = 0
        elif name in WINDOW:
            if m.reg('hl') == (WIDE_FIRST if name == 'copy.wide' else SMALL_FIRST):
                self.picture[:] = CLEAR
                if m.peekw(m.reg('sp') + 2) not in PLAIN_COPY:
                    v = self.own.reshape(256, 256)[32:160].astype(np.uint8)                                # not-address: lines of it
                    self.picture[8:136] = np.where(v > 0, v, CLEAR)                                        # not-address: lines of it
                self.window = WINDOW[name]
                self.frames += 1
                self.first_piece = True
            else:
                self.first_piece = False
        elif name.startswith('cursor'):
            h = m.reg('hl')
            y, x = h >> 8 & 0x18 | h >> 5 & 7, h & 31
            cell = slice(8 * y, 8 * y + 8), slice(8 * x, 8 * x + 8)
            if name == 'cursor.rest':
                if self.kept is not None:
                    self.picture[cell] = self.kept
            else:
                self.kept = self.picture[cell].copy()
                self.picture[cell] = CLEAR
        return True


class Next(bankednext.BankedNext):
    def __init__(self, patch, fast=FAST):
        pages = {2 * b + h: d[h * PAGE:(h + 1) * PAGE] for b, d in patch.extra_banks.items() for h in (0, 1)}
        pages.update({p: bytes([CLEAR]) * PAGE for p in range(28, 40)})                                    # not-address: the two pictures, as the start leaves them
        rom = bytes(patch.altrom_low[1]) + bytes(patch.page)
        bankednext.BankedNext.__init__(self, pages, (rom, rom), t_line=LINE_T, lines=LINES, fast=fast)
        self.clip = []

    def nextreg(self, reg, v):
        if reg == 0x18:
            self.clip = (self.clip + [v])[-4:]
        bankednext.BankedNext.nextreg(self, reg, v)

    def at(self, pc, p):
        return pc >= 0x3800 if p == bankednext.ROM else pc < STACK                                         # not-address: the entries in the ROM

    def shown(self):
        b = 2 * self.nr.get(0x12, 14)                                                                      # not-address: 16K banks -> pages
        return np.frombuffer(b''.join(self.page(b + i) for i in range(6)), np.uint8).reshape(192, 256)     # not-address: size of a screen


class Check:
    def __init__(self, patch, collect=0, first=0, fast=FAST, seen=None):
        self.patch, self.next, self.twin, self.first = patch, Next(patch, fast), Twin(patch.outline), first
        self.c, self.bad, self.examples = collections.Counter(), collections.Counter(), {}
        self.own, self.number = lookcheck.Own(), {(b, a): i for i, (b, a, _k) in enumerate(U.pictures())}
        self.collect, self.states, self.seen = collect, collections.defaultdict(list), seen
        built = {a: (old, new) for a, old, new in patch.sites}
        self.site = {S(n): (n, rest(n)) + built.get(S(n), (None, None)) for n, _e in U.JUMPS + U.CALLS}
        self.on, self.open, self.last, self.passes, self.mark = False, None, 0, [], None
        self.t, self.per = [0.0, 0.0], collections.defaultdict(lambda: [0, 0.0, 0.0])

    def compare_figure(self, frame, m):
        """The build's ready picture of this figure against the mask in the original's own picture data: every dot of the figure, no other"""
        de = m.reg('de')
        i = self.number.get((m.out7ffd & 7, de))
        if i is None:
            return
        at = 512 * (i % 32)                                             # not-address: bytes of a picture, pictures of a bank
        v = np.frombuffer(self.patch.extra_banks[U.PG_PIC // 2 + i // 32][at:at + 512], np.uint8)       # not-address: the same
        half = np.stack([v >> 4, v & 15], 1).reshape(2, 32, 16)                                         # not-address: halves of a picture
        full = np.hstack([half[0], half[1]])
        mask = np.unpackbits(np.array([m.peek(de + k) for k in range(0, 96, 2)], np.uint8).reshape(24, 2), axis=1)       # not-address: a picture's mask bytes
        body = {(int(x) - 1, int(y) - 1) for y, x in zip(*np.nonzero((full > 0) & (full != U.LINE)))}
        self.own.add(frame, U.KINDS[self.twin.kinds[m.out7ffd & 7, de]], body, {(int(x), int(y)) for y, x in zip(*np.nonzero(mask))})

    def stops(self):
        return set(self.site) | {x[1] for x in self.site.values()} | {PASS}

    def fail(self, key, frame, what=''):
        self.bad[key + '!'] += 1
        if len(self.examples.setdefault(key + '!', [])) < 3:
            self.examples[key + '!'].append((frame, what))

    def hit(self, frame, m):
        if frame < self.first:
            return
        pc, t = m.reg('pc'), designsim.T(m)
        if self.open and pc == self.open[1]:
            self.close(frame, m, t)
            self.open, self.last = None, t
        if pc == PASS:
            if self.mark is not None:
                a, o, b = self.mark
                self.passes.append((frame, t - a, self.t[0] - o, self.t[1] - b, len(self.twin.figs)))
            self.mark = t, self.t[0], self.t[1]
        if pc in self.site and not self.open:
            name = self.site[pc][0]
            if not self.on:                             # from the first whole view on
                if name != 'view.restore':
                    return
                self.on = True
            if len(self.states[name]) < self.collect and (not name.startswith('tile') or any(
                    m.peek(m.reg('de') + i) for i in range(64) if i & 2 == {'tile.left': 0, 'tile.right': 2}.get(name, i & 2))):       # not-address: not an empty one
                self.states[name].append(m.copy())
            self.start(frame, m, pc, t)

    def start(self, frame, m, pc, t):
        name, out, old, new = self.site[pc]
        if name == 'figure.plot':
            self.compare_figure(frame, m)
        if not self.twin.event(name, m):
            self.fail('a figure with a picture that is not known', frame, hex(m.reg('de')))
        n = self.next
        if new is None:                                     # not hooked (a planted fault): the original's own code, nothing on Layer 2
            if name in OFF and n.layer2:
                self.fail(name + ': Layer 2 is still on', frame)
            if name.startswith('cursor'):
                self.look(name, frame)
            return
        n.load(lambda p: m.mem[p * PAGE:(p + 1) * PAGE].tolist(), m.out7ffd, m.R, gap=t - self.last if self.last else 0)
        n.R[hooklib.PC] = pc
        n.mem[pc:pc + 3] = list(new)
        try:
            took = n.run(out, ok=n.at)
        except (RuntimeError, ValueError) as e:
            self.fail(name + ' never came back', frame, str(e))
            raise Lost(str(e))
        n.mem[pc:pc + 3] = list(old)
        self.open = name, out, t, took
        self.c[name] += 1
        self.c['figures'] += name == 'figure.plot'

    def close(self, frame, m, t):
        name, _out, t0, took = self.open
        n, o = self.next, t - t0
        for v, x in ((0, o), (1, took)):
            self.t[v] += x
            self.per[name][1 + v] += x
        self.per[name][0] += 1
        for i in CMP[:24]:
            if i != NOT_KEPT and int(m.R[i]) != int(n.R[i]):
                self.fail('%s: register %s' % (name, REGS[i]), frame, (int(m.R[i]), int(n.R[i])))
        sp = m.reg('sp')
        d = np.nonzero(m.view()[0x4000:] != np.array(n.mem[0x4000:], np.uint8))[0] + 0x4000                # not-address: start of RAM
        d = d[(d < sp - STACK_MAX) | (d >= sp)]
        if len(d):
            self.fail(name + ': memory', frame, (len(d), [hex(x) for x in d[:4]]))
        b = 2 * (m.out7ffd & 7)
        if n.slot != [bankednext.ROM, bankednext.ROM, 10, 11, 4, 5, b, b + 1]:                              # not-address: the game's own pages
            self.fail(name + ': slots', frame, n.slot[:])
        if n.nr[7] & 3:
            self.fail(name + ': speed', frame)
        if name in OFF and n.layer2:
            self.fail(name + ': Layer 2 is still on', frame)
        if name in WINDOW and n.layer2 != 2:
            self.fail(name + ': Layer 2 is off', frame)
        if name in WINDOW or name.startswith('cursor'):
            self.look(name, frame)

    def look(self, name, frame):
        """The picture shown, dot by dot"""
        n = self.next
        if self.twin.window:
            y0, y1, x0, x1 = self.twin.window
            want, got = self.twin.picture[y0:y1, x0:x1], n.shown()[y0:y1, x0:x1]
            wrong = int((want != got).sum())
            self.c['dots compared'] += want.size
            self.c['figure dots'] += int((want != CLEAR).sum())
            if wrong:
                self.fail(name + ': the picture', frame, '%d dots' % wrong)
            if n.clip and n.clip != [x0, x1 - 1, y0, y1 - 1]:
                self.fail(name + ': the clip window', frame, n.clip)
            if self.seen is not None and name in WINDOW and self.twin.first_piece:
                self.seen.add(frame, *({v >> 4 for v in np.unique(x).tolist() if v != CLEAR} for x in (want, got)))

    def result(self):
        self.c.update(self.bad)
        self.c['view copies'] = self.twin.frames
        self.c['passes'] = len(self.passes)
        return self.c


class Lost(Exception):
    """A hook did not come back: nothing behind it can be compared"""


def play(patch, path, stop=None, **k):
    """-> the Check after the recording, or its first `stop` frames"""
    c = Check(patch, **k)
    try:
        _m, c.c['frames'], why = designsim.walk(path, c.stops(), c.hit, last=stop or 9999999)              # not-address: a count of frames
        if why:
            c.c['ends: %s' % str(why)[:80]] = 1
    except Lost:
        pass
    c.result()
    return c


# ---- unit cases -------------------------------------------------------------------------------------------------------------------
def step(c, m, key=0):
    """One hook from this state, on the build and on the original, compared"""
    c.hit(key, m)
    stop = c.site[m.reg('pc')][1]

    def hit(_q, pc):
        if pc == stop:
            raise designsim._Stop
    m.keys_idle()
    for _ in range(400):                                    # not-address: far more than the longest of them
        try:
            m.run(60000, {stop}, hit)                       # not-address: count of instructions
        except designsim._Stop:
            c.hit(key, m)
            return
    raise ValueError('the original does not come to 0x%04X' % stop)


SPOTS = tuple((y, x) for y in (32, 61, 96, 135) for x in (2, 13, 27))       # not-address: lines and columns of the view buffer: its corners, its middle


def unit_tests(patch, states, few=False):
    """What the recordings reach seldom or never -> Counter (keys ending in FAIL! are faults): every picture at every one of its four places
    in a byte, over the whole view; the boxes and the map, which put the figures away; the cursor over a figure. few: a sample, for the
    planted faults."""
    out = collections.Counter()
    need = [n for n in ('view.restore', 'figure.plot', 'copy.wide') if not states.get(n)]
    if need or len(states['copy.wide']) < 3:                # not-address: a copy is three pieces
        out['no state of %s FAIL!' % ', '.join(need or ['a whole view copy'])] = 1
        return out

    def turn(m, like, bank=None):
        """The state's registers and paging over the running memory. A new machine: the compiled one keeps the bank it had."""
        port = like.out7ffd if bank is None else like.out7ffd & 0xF8 | bank
        m.write_port(m.R, hwaddr.PORT_PAGING_7FFD, port)
        m = m.copy()
        for i in range(24):
            m.R[i] = like.R[i]
        m.reg('sp', like.reg('sp'))
        m.reg('pc', like.reg('pc'))
        sp = like.reg('sp')
        for i in range(8):                                  # not-address: the return addresses on the stack
            m.poke(sp + i, like.peek(sp + i))
        return m
    def figure(m, i, sh, y, x):
        bank, a, _kind = names[i]
        m = turn(m, states['figure.plot'][0], bank)
        m.reg('de', a)
        p, sp = S('figure.shift%d' % sh), m.reg('sp')
        m.reg('hl', p)                                      # as the game leaves it, just stored
        to = 0x4000 + 32 * y + x                            # not-address: 32 bytes a line
        m.poke(sp, to & 255, to >> 8)
        for at in (S('figure.call'), S('figure.call') + 3):     # both bytes of a line: two calls, one behind the other
            m.poke(at, p & 255, p >> 8)
        step(c, m)
        return m

    def shown_view(m):
        for like in states['copy.wide'][:3]:                # not-address: its three pieces
            m = turn(m, like)
            step(c, m)
        return m
    pics = [(i, sh) for sh in (0, 2, 4, 6) for i in range(len(U.pictures()))]
    pics = pics[::97] if few else pics                      # not-address: a sample
    names = U.pictures()
    try:
        for at in range(0, len(pics), 8):                   # not-address: eight figures a view, one over the other here and there
            c = Check(patch)
            m = states['view.restore'][0].copy()
            step(c, m)
            for k, (i, sh) in enumerate(pics[at:at + 8]):   # not-address: the same
                m = figure(m, i, sh, *SPOTS[(at // 8 + k * 5) % len(SPOTS)])
            for j, name in enumerate(('tile.full', 'tile.left', 'tile.right')):         # scenery in front of the last three, further down each time
                y, x = SPOTS[(at // 8 + (k - j) * 5) % len(SPOTS)]          # not-address: a figure's spot
                for v, like in enumerate(states.get(name, [])[:4]):         # not-address: a few of them
                    m = turn(m, like)
                    m.reg('hl', 0x4000 + 32 * (y + 5 * v) + x)              # not-address: 32 bytes a line
                    step(c, m)
                    out['scenery over a figure'] += 1
            m = shown_view(m)
            if at == 0:                                     # the same view without a figure, then with others at the same places
                m = turn(m, states['view.restore'][0])
                step(c, m)
                m = shown_view(m)
                for _ in range(9):                          # not-address: views enough to fill the list if nothing empties it
                    m = turn(m, states['view.restore'][0])
                    step(c, m)
                    for k in range(8):                      # not-address: the same
                        m = figure(m, (len(names) - 1 - 13 * k) % len(names), 0, *SPOTS[k * 5 % len(SPOTS)])         # not-address: other kinds
                m = shown_view(m)
                out['views without and with other figures behind one with'] = 1
            for v, x in c.bad.items():
                out['pictures: %s FAIL!' % v[:-1]] += x
            for v, x in c.examples.items():
                out['  picture %d on, %s %s' % (pics[at][0], v, x[:1])] = 1
            out['pictures at a place'] += len(pics[at:at + 8])
            out['figure dots'] += c.c['figure dots']
            if at == 0:
                shown = m, c
        m, c = shown
        if states.get('cursor.draw') and states.get('cursor.rest'):         # the cursor's cell with a figure in it: out of the picture, then back
            draw = states['cursor.draw'][0]
            row, column = 8, 14                             # not-address: in the view
            cell = draw.reg('hl') & 0xE000 | (row & 0x18) << 8 | (row & 7) << 5 | column            # not-address: which screen, then row and column
            m = turn(m, states['view.restore'][0])
            step(c, m)
            for i in (0, 60, 130):                          # not-address: three kinds, one over the other
                m = figure(m, i, 0, 8 * row + 16, column - 1)                          # not-address: a cell in the figure's middle
            m = shown_view(m)
            for name in ('cursor.draw', 'cursor.rest'):
                m = turn(m, draw)
                m.reg('pc', S(name))
                m.reg('hl', cell)
                step(c, m)
                out['the cursor over a figure'] += 1
        for v, x in c.bad.items():
            out['view and cursor: %s FAIL!' % v[:-1]] += x
        for name in OFF:                                    # the figures are on: each of these must put them away
            q, d = m.copy(), Check(patch)
            d.next, d.twin, d.on = c.next, c.twin, True
            c.next.layer2 = 2
            q.reg('pc', S(name))
            step(d, q)
            for v, x in d.bad.items():
                out['%s FAIL!' % v[:-1]] += x
            out['the figures put away'] += 1
    except Lost as e:
        out['a hook never came back: %s FAIL!' % str(e)[:80]] += 1
    return out


NEGATIVES = {'the list of figures is never emptied': dict(poke={'h_rest.neg_list': bytes(3)}),
             'a figure\'s dots are not marked': dict(poke={'remember.neg_own': bytes(1)}),
             'the new picture is not shown': dict(poke={'frame.neg_flip': bytes(3)}),
             'Layer 2 stays on': dict(poke={'h_off.neg_off': bytes(3)}),
             'scenery drawn by the right half does not cut': dict(unhook=('tile.right',)),
             'the cursor stands behind the figures': dict(unhook=('cursor.draw',)),
             'a box is drawn with the figures on': dict(unhook=('box.pause',)),
             'the scan map is drawn with the figures on': dict(unhook=('scan.start',))}


def negative_patches(make):
    """make(**options) -> an applied Patch; -> [(name, Patch with one fault)]"""
    return [(n, make(**k)) for n, k in NEGATIVES.items()]
