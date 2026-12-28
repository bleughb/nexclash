"""`python -m nexclash.beamcheck ORIGINAL.z80 BUILD.nex --rzx REC.rzx --notes games/X.md [--windows N] [--released]` -
the beam check: which figures of the finished build are SHOWN half moved, with their parts apart, late, or left on a new room.

A verify compares memory when a hook ends; the television shows what the memory held when the beam passed. Here every write of
the build's sprite attributes and every store of the original into its screen gets its time, and each picture is put together a
row at a time from what stood there when the beam came:
- `half moved`: a sprite whose place changed while the beam was in it: its top at the old place, its bottom at the new.
- `apart`: two touching sprites that make the same step, one of them shown a picture (up to APART) later: a figure moved by two
  draw calls with the beam, or a frame's end, between them.
- `late`: a step shown LATE or more pictures after the original's own drawing of it was on the screen.
- `old room`: while the original builds another room (half the cells change within BUILD frames) a sprite of the room before
  still stands where the original has drawn the new one and no figure.
The original's own flaws are no faults: it is put together the same way, and where its picture of the same step is mixed too, the
event counts as `own`. Its half-drawn steps are counted over the same figures ("does the game gain by sprites?").

The sample (minutes, not the whole recording): the recording is played once by the fast simulator; the ROOMS biggest changes of
the screen give a window each (BEFORE frames before it to AFTER after), and `--windows` more (default 3) lie evenly over the rest.
Each is cut into a recording of its own (rzx.cut) and played as windowcheck plays one: the original by the recording, the build
locked to its game points; the first WARM frames are not judged (the build's figures come with their first plot).

The clock: the original's T in the frame (the replay's); the build's is set to it at every game point it is not behind at, and runs on with its own
instructions at their own speed (NR 0x07). Not modelled: contention, the time of a DMA, Layer 2, the tilemap (windows that show one
are not judged, and said), a game that shows its second screen. Fewer than SHOW rows on one side of the beam are not called torn;
fewer than TIMES events of a kind are a note.
ADVISORY, not a gate: on Sir Fred the build known to tear has 26 `half moved` in 398 steps, its repaired release still 10 in 404, not
yet proven on a machine. A sprite is followed by its number: a build that gives its numbers to other figures as they
pass can be named for it. Look at the frames it names, one paused picture at a time. No step of a sprite seen: NOT REACHED, never a pass. Exit 0 passed (or only a warning,
--released: the caller compares the MD5), 1 FAULT, 2 not run or NOT REACHED.
"""
import argparse
import collections
import os
import sys
import tempfile

from . import hookdiff as hd
from . import windowcheck as wc

FT, LINE, TOP = 69888, 224, 64 * 224      # T of a frame, of a line, from the interrupt to the first pixel row (48K)
MULT = (8, 4, 2, 1)
ROOMS, BEFORE, AFTER, WARM, EVEN = 2, 45, 25, 30, 90
BUILD, APART, LATE, SHOW, TIMES = 8, 3, 2, 2, 3
OLD_ROOM = 2               # pictures an old figure may not stand on the new room
JOIN = 300                 # T: the attribute bytes of one sprite written within this are one change
KINDS = ('half moved', 'apart', 'late', 'old room')


class Timed(hd.Sprites):
    """The sprite layer with a log: (time, sprite, its five bytes) at each change, (time, None, NR 0x15)."""
    log, clock = None, None

    def copy(self):
        s = hd.Sprites.copy(self)
        s.__class__ = Timed
        s.log, s.clock = self.log, self.clock
        return s

    def _noted(self, f, *a):
        n = self.aidx
        old = list(self.attrs[n])
        r = f(self, *a)
        if self.log is not None and self.attrs[n] != old:
            self.log.append((self.clock(), n, tuple(self.attrs[n])))
        return r

    def port(self, port, v):
        return self._noted(hd.Sprites.port, port, v)

    def nextreg(self, reg, v):
        if reg == 0x15 and self.log is not None:
            self.log.append((self.clock(), None, v))
        return self._noted(hd.Sprites.nextreg, reg, v)


class Run(wc.Run):
    """windowcheck's lockstep with the build's clock."""

    def __init__(self, *a, **k):
        wc.Run.__init__(self, *a, **k)
        self.now = self.at_t = 0.0
        self.was, self.speed, self.asleep = self.b.R[25], 0, False

    def tick(self):
        b, t = self.b, self.b.R[25]
        self.now += (t - self.was) * MULT[self.speed] / 8
        if self.asleep:                         # a HALT inside a hooked routine (no game point ends it): to the next interrupt
            self.now = (self.now // FT + 1) * FT
        self.asleep = False
        self.was, self.speed = t, b.st['nr'].get(7, 0) & 3
        if len(b.st.get('nrlog', ())) != b.st.get('_nrpos', 0):
            b.sync_nr()

    def game_b(self, pc):
        self.tick()
        self.asleep = self.b.peek(pc) == 0x76
        return wc.Run.game_b(self, pc)

    def sync(self, state, regs=False):
        self.tick()
        out = wc.Run.sync(self, state, regs)
        if len(state) > 2:
            self.now, self.asleep = max(self.now, state[2]), False       # a hook that ran past the frame's end stays late
        self.was = self.b.R[25]
        return out


class Original(wc.Original):
    """windowcheck's original with the time of each screen store: frame number * FT + T."""

    def on_sim(self, sim):
        wc.Original.on_sim(self, sim)
        self.stores, self.screens, self.owns, self.second = [], {}, {}, False

    def time(self):
        return self.frame * FT + self.R[25] % FT

    def on_write(self, a, v, pc, mem):
        if self.R is not None and 0x4000 <= a < 0x5800 and self.peek(a) != v:
            self.stores.append((self.time(), a - 0x4000, v))
        wc.Original.on_write(self, a, v, pc, mem)

    def on_frame(self, n):
        self.screens[n], self.owns[n] = self.screen(), bytes(self.marks.own)     # as frame n begins
        self.second |= not self.flat and bool(self.mem.o7ffd & 8)
        wc.Original.on_frame(self, n)

    def when(self):
        return (float(self.time()),)


# ------------------------------------------------------------------ the pictures

def beam(f, row):
    """When the beam reaches a paper row in the picture of frame f."""
    return f * FT + TOP + LINE * row


def places(attrs, extent):
    """{sprite: (x1, y1, x2, y2)} on the paper, of the shown sprites: their opaque pixels (extent(pattern) in 0-15)."""
    out, anchor = {}, None
    for n, a in enumerate(attrs):
        five = a[3] & 0x40
        rel = five and a[4] & 0xC0 == 0x40
        if rel:
            if anchor is None:
                continue
            ox, oy = a[0] - 256 if a[0] & 128 else a[0], a[1] - 256 if a[1] & 128 else a[1]
            x, y, pat = anchor[0] + ox, anchor[1] + oy, a[3] & 63
        else:
            x, y, pat = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8 if five else a[1], a[3] & 63
            anchor = (x, y) if a[3] & 0x80 else None
        if not a[3] & 0x80:
            continue
        sx, sy = (1 << (a[4] >> 3 & 3), 1 << (a[4] >> 1 & 3)) if five else (1, 1)
        u1, v1, u2, v2 = (0, 0, 15, 15) if rel or a[2] & 14 else extent(pat)
        box = x - 32 + u1 * sx, y - 32 + v1 * sy, x - 32 + (u2 + 1) * sx - 1, y - 32 + (v2 + 1) * sy - 1
        if box[0] < 256 and box[2] >= 0 and box[1] < 192 and box[3] >= 0:
            out[n] = box
    return out


def extents(spr):
    memo = {}

    def extent(p):
        if p not in memo:
            px = [(i & 15, i >> 4) for i in range(256) if spr.pattern[(p << 8) + i] != 0xE3]
            memo[p] = (min(x for x, _ in px), min(y for _, y in px), max(x for x, _ in px), max(y for _, y in px)) if px else (0, 0, 15, 15)
        return memo[p]
    return extent


def build_frames(log, start, extent, first, last):
    """[{sprite: (status, box)}] of frames first..last: 'whole' at one place through the picture, or 'torn'; and what the registers
    hold as each picture ends. start: (attributes, NR 0x15) before the log."""
    attrs, on, i = [tuple(a) for a in start[0]], start[1], 0
    log = [e for k, e in enumerate(log) if not any(o[1] == e[1] and o[0] - e[0] <= JOIN for o in log[k + 1:k + 6])]
    shown, held = {}, {}

    def upto(t):
        nonlocal i, on
        moved = False
        while i < len(log) and log[i][0] <= t:
            _, n, v = log[i]
            if n is None:
                moved, on = moved or (v ^ on) & 1, v
            elif attrs[n] != v:
                moved, attrs[n] = True, v
            i += 1
        return moved
    for f in range(first, last + 1):
        upto(beam(f, -1))
        now = places(attrs, extent) if on & 1 else {}
        steps = [(0, now)]
        for r in range(0, 192):
            if i < len(log) and log[i][0] <= beam(f, r - 1) and upto(beam(f, r - 1)):
                steps.append((r, places(attrs, extent) if on & 1 else {}))
        end, pic = steps[-1][1], {}
        for n in set(now) | set(end):
            a, b = now.get(n), end.get(n)
            if a == b:
                if a:
                    pic[n] = 'whole', a
                continue
            rows = collections.Counter()
            for k, (r0, at) in enumerate(steps):
                r1 = steps[k + 1][0] if k + 1 < len(steps) else 192
                box = at.get(n)
                if box:
                    rows[box] += max(0, min(r1, box[3] + 1) - max(r0, box[1]))
            tall = lambda c: min(191, c[3]) - max(0, c[1]) + 1 if c else 0             # noqa: E731
            if rows[a] >= tall(a) - SHOW + 1 and rows[b] < SHOW:
                if a:
                    pic[n] = 'whole', a
            elif rows[b] >= tall(b) - SHOW + 1 and rows[a] < SHOW:
                if b:
                    pic[n] = 'whole', b
            else:
                pic[n] = 'torn', b or a
        shown[f], held[f] = pic, end
    return shown, held


def original_frames(screens, stores, first, last):
    """{frame: the bitmap as the television showed it}."""
    out, i = {}, 0
    rows = [TOP + LINE * wc._xy(b)[1] for b in range(6144)]
    for f in range(first, last + 1):
        scr = bytearray(screens[f][:6144])
        while i < len(stores) and stores[i][0] < f * FT:
            i += 1
        while i < len(stores) and stores[i][0] < (f + 1) * FT:
            t, b, v = stores[i]
            if t - f * FT <= rows[b]:
                scr[b] = v
            i += 1
        out[f] = bytes(scr)
    return out


def bytes_of(*boxes):
    out = set()
    for x1, y1, x2, y2 in boxes:
        for y in range(max(0, y1), min(191, y2) + 1):
            for c in range(max(0, x1) >> 3, (min(255, x2) >> 3) + 1):
                out.add((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | c)
    return out


def _near(a, b):
    return a[0] <= b[2] + 1 and b[0] <= a[2] + 1 and a[1] <= b[3] + 1 and b[1] <= a[3] + 1


def _step(a, b):
    """How far box a went to b, or None (another shape: another picture)."""
    d = b[0] - a[0], b[1] - a[1]
    return d if d != (0, 0) and (b[2] - a[2], b[3] - a[3]) == d and max(map(abs, d)) <= 32 else None


def judge(shown, held, orig, screens, owns, first, last, skip=()):
    """-> Counter of steps, events [(kind, frame, box)], Counter of the original's own. skip: frames not judged."""
    c, events, own = collections.Counter(), [], collections.Counter()
    ok = lambda *fs: all(first <= f <= last and f not in skip for f in fs)      # noqa: E731

    def mixed(boxes, f, g):
        """The original's bytes in the boxes on picture f, between pictures f - 1 and g: None nothing changed there, else mixed?"""
        px = [b for b in bytes_of(*boxes) if orig[f - 1][b] != orig[g][b]]
        new = sum(orig[f][b] == orig[g][b] for b in px)
        return None if not px else 0.1 * len(px) <= new <= 0.9 * len(px)

    def note(kind, f, g, boxes):
        m = mixed(boxes, f, g)
        if m:
            own[kind] += 1
        elif m is not None or kind == 'half moved':
            events.append((kind, f, (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))))
        else:
            c['not matched to the original'] += 1
    for f in range(first + 1, last):
        if not ok(f - 1, f, f + 1):
            continue
        p, q, r = shown[f - 1], shown[f], shown[f + 1]
        went, seen = {}, set()
        for n, (how, box) in q.items():
            a = p.get(n, ('', None))
            if how == 'torn':
                b = r.get(n, ('', None))
                if a[0] == b[0] == 'whole' and _step(a[1], b[1]):
                    c['steps'] += 1
                    note('half moved', f, f + 1, (a[1], b[1]))
            elif a[0] == 'whole' and _step(a[1], box):
                went[n] = _step(a[1], box)
                c['steps'] += 1
                px = [b for b in bytes_of(a[1], box) if orig[f - 1][b] != orig[f][b]]
                c['steps with the original'] += bool(px)
                back = [k for k in range(1, 8) if ok(f - k - 1)]                 # when had the original shown this step?
                if not px and back:
                    was = [k for k in back if any(orig[f - k - 1][b] != orig[f - k][b] for b in bytes_of(a[1], box))]
                    if was and was[0] >= LATE and all(shown[f - j].get(n) == a for j in range(1, was[0] + 2) if ok(f - j)):
                        events.append(('late', f - was[0], box))
        for n, d in went.items():                               # n goes; a neighbour makes the same step later
            for m, (how, box) in p.items():
                if m == n or how != 'whole' or m in went or q.get(m) != ('whole', box) or not _near(p[n][1], box):
                    continue
                g = next((g for g in range(f + 1, f + APART + 1) if ok(g) and shown[g].get(m) != q[m]), None)
                if g is None or shown[g].get(m, ('', None))[0] != 'whole' or _step(box, shown[g][m][1]) != d or (n, d) in seen:
                    continue
                h = held.get(f, {})
                steady = all(shown[k].get(n) == q[n] for k in range(f, g + 1))
                if steady or (n in h and m in h and (h[m][0] - h[n][0], h[m][1] - h[n][1]) == (box[0] - p[n][1][0], box[1] - p[n][1][1])):
                    seen.add((n, d))
                    note('apart', f, g, (p[n][1], q[n][1], box, shown[g][m][1]))
    rooms, f = [], first + BUILD
    while f <= last:
        if cells(screens[f - BUILD], screens[f]) > 384:
            rooms.append(next(g for g in range(f - BUILD, f) if g == f - 1 or cells(screens[g], screens[g + 1]) > 384 // BUILD))
            f += 4 * BUILD
        f += 1
    c['rooms built'] = len(rooms)
    ink = lambda f, area: sum(bin(owns[f][b]).count('1') for b in area)      # noqa: E731
    left = collections.defaultdict(list)
    for f0 in rooms:
        for f in range(max(first, f0) + 1, min(last - 1, f0 + 3 * BUILD) + 1):
            for n, (how, box) in shown[f].items() if ok(f) else ():
                area = bytes_of(box)
                if how != 'whole' or shown[f - 1].get(n) != (how, box):
                    continue
                k = max(range(max(first, f - 3 * BUILD), f), key=lambda k: ink(k, area))       # the figure as the original had it here
                if ink(k, area) > 2 * max(ink(f, area), ink(f + 1, area)) and \
                        sum(orig[f][b] != orig[k][b] for b in area) * 2 > sum(bool(owns[k][b]) for b in area):
                    left[n, box].append(f)
    for (n, box), fs in left.items():
        if len(fs) >= OLD_ROOM:
            events.append(('old room', fs[0], box))
            c['old room pictures'] = max(c['old room pictures'], len(fs))
    return c, events, own


def cells(a, b):
    """Character cells that differ between two screens (bitmap, attributes)."""
    diff = {wc._cell(i) - 6144 for i in range(6144) if a[i] != b[i]}
    return len(diff | {i for i in range(768) if a[6144 + i] != b[6144 + i]})


# ------------------------------------------------------------------ the run

def sample(rzx, windows=3):
    """[(first frame, frames, why)] of a recording: its biggest changes of the screen, and windows evenly over it."""
    from . import rzx as RZ
    past, big, n = collections.deque(maxlen=BUILD + 1), [], [0]

    def on_frame(f, mem):
        n[0] += 1
        if f % 4 == 0:
            m = mem.memory[1] if hasattr(mem, 'memory') else mem
            scr = bytes(m[:6912]) if hasattr(mem, 'memory') else bytes(m[0x4000:0x5B00])
            if past and scr != past[0]:
                k = cells(past[0], scr) if sum(a != b for a, b in zip(past[0][6144:], scr[6144:])) > 60 or past[0][:2048] != scr[:2048] else 0
                if k > 384:
                    big.append((k, f))
            past.append(scr)
    past = collections.deque(maxlen=2)
    RZ.scan(rzx, on_frame)
    out, total = [], n[0]
    for k, f in sorted(big, reverse=True):
        if len(out) < ROOMS and f > BEFORE + 10 and all(abs(f - BEFORE - s) > BEFORE + AFTER for s, _, _ in out):
            out.append((f - BEFORE, BEFORE + AFTER, 'the screen changes at frame %d (%d cells)' % (f, k)))
    for k in range(windows):
        f = max(1, total * (2 * k + 1) // (2 * windows))
        if f + WARM + 10 < total and all(f + EVEN < s or s + m < f for s, m, _ in out):
            out.append((f, EVEN, 'evenly'))
    return sorted(out), total


def play(b, own, rzx, ranges, boot):
    """One cut recording through both sides -> (counts, events, own) or raises ValueError (why it is not judged)."""
    from . import pacerun, simrun
    got = {}

    def segment(start, log, run):
        (ram, o7), regs, scr = start
        b.restore(boot)
        wc._put_screen(b, scr, o7)
        wc.Run.sync(run, ((ram, o7), regs), regs=True)
        s = b.sprites
        for a in s.attrs:
            a[3] &= 0x7F
        s.__class__ = Timed
        s.log, s.clock = [], lambda: run.now
        begin = [list(a) for a in s.attrs], b.st['nr'].get(0x15, 0)
        run.was, run.now, run.speed = b.R[25], 0.0, b.st['nr'].get(7, 0) & 3
        ports, clock = b.ports, lambda: int(run.now)
        if not isinstance(ports.inner, pacerun.Ports):              # hook code that waits for the beam reads this clock's line
            ports.inner = pacerun.Ports(ports.inner, (), clock, b.st)
        ports.inner.clock = clock
        info, layers = {}, collections.Counter()
        run.run_build(log, info=info, on_frame=lambda e, pic: layers.update([pic[2]] if pic[2] else []))
        got.update(log=s.log, begin=begin, lost=[f for f, _ in info.get('lost', [])], layers=layers, spr=b.sprites, n=len(log))
    o = Original(lambda o: Run(o, b, own), ranges, segment)
    frames = simrun.play_rzx(rzx, o)
    o.finish()
    if not got:
        raise ValueError('no frame was played')
    if got['layers']:
        raise ValueError(', '.join(got['layers']))
    if o.second:
        raise ValueError('the game shows its second screen')
    if len(got['lost']) > 0.1 * max(got['n'], 1):
        raise ValueError('lockstep lost in %d of %d frames' % (len(got['lost']), got['n']))
    first, last = min(WARM, frames // 3), max(o.screens) - 1
    shown, held = build_frames(sorted(got['log'], key=lambda e: e[0]), got['begin'], extents(got['spr']), 1, last)
    orig = original_frames(o.screens, o.stores, 1, last)
    return judge(shown, held, orig, o.screens, o.owns, first, last, {f + k for f in got['lost'] for k in (-1, 0, 1, 2)})


def check(b, own, rzx, ranges, windows=3, say=None):
    """-> result dict over the sample of each recording."""
    from . import rzx as RZ
    res = {'windows': [], 'counts': collections.Counter(), 'events': [], 'own': collections.Counter(), 'total': 0}
    boot = b.save()
    with tempfile.TemporaryDirectory() as t:
        for path in rzx:
            picks, total = sample(path, windows)
            res['total'] += total
            for k, (at, n, why) in enumerate(picks):
                if say:
                    say('window %d of %d: frame %d, %s' % (k + 1, len(picks), at, why))
                part = os.path.join(t, 'w%d.rzx' % k)
                try:
                    RZ.cut(path, at, n, part)
                    c, ev, w = play(b, own, part, ranges, boot)
                except Exception as e:                       # noqa: BLE001 - a window that cannot be played is said, never a pass
                    res['windows'].append((at, n, why, 'not judged: %s' % e))
                    continue
                res['windows'].append((at, n, why, '%d steps' % c['steps']))
                res['counts'] += c
                res['own'] += w
                res['events'] += [(kind, f + at, box) for kind, f, box in ev]
    by = collections.Counter(e[0] for e in res['events'])
    res['by'] = by
    res['faults'] = [k for k in KINDS if by[k] >= (1 if k == 'old room' else TIMES)]
    res['verdict'] = 'FAULT' if res['faults'] else 'PASS' if res['counts']['steps'] else 'NOT REACHED'
    return res


def lines(res, released=False):
    c = res['counts']
    out = ['Beam check: %s%s' % (res['verdict'], ': no step of a sprite was shown in the windows judged' if res['verdict'] == 'NOT REACHED' else
                                 ' (a warning: released as it is, cure it in the next version)' if released and res['faults'] else ''),
           '  %d window(s) of %d recorded frames: %d steps of sprites seen, %d room(s) built; the original itself: %s' % (
               len(res['windows']), res['total'], c['steps'], c['rooms built'],
               ', '.join('%s %d' % (k, res['own'][k]) for k in KINDS if res['own'][k]) or 'none of these flaws at those steps')]
    out += ['  window at %d, %d frames (%s): %s' % w for w in res['windows']]
    for k in KINDS:
        ev = [e for e in res['events'] if e[0] == k]
        if ev:
            out.append('  %s %s: %d time(s)%s: %s' % ('Fault' if k in res['faults'] else 'Note ', k, len(ev),
                                                      ', up to %d pictures' % c['old room pictures'] if k == 'old room' else '',
                                                      ', '.join('frame %d %s' % e[1:] for e in ev[:5]) + (' ...' if len(ev) > 5 else '')))
    return out


def run_files(z80, nex, rzx, ranges, windows=3, say=None):
    o, b, _ = hd.start_sides(z80, nex)
    return check(b, hd.own_bytes(o, b), rzx, ranges, windows, say)


# ------------------------------------------------------------------ the made-up game

P1, P2, WAIT, ROOM = 0x8800, 0x8900, 0x8A00, 0x9000


def made_up_game(wait=0):
    """48K: a figure of two 8 x 8 parts, one under the other (y 32, y 40), steps right every second frame: each part by a routine of its
    own (P1, P2), wait * 64 loops of 13 T between them. At frame 60 another room comes: the screen filled, no figure for 20 frames."""
    mem = [0] * 0x10000
    mem[0x5800:0x5B00] = [0x07] * 768
    mem[0xFE00:0xFF01] = [0xFD] * 257
    mem[0xFDFD:0xFDFF] = [0xFB, 0xC9]
    w = lambda a: (a & 255, a >> 8)                                      # noqa: E731
    m = hd._Asm(mem)
    m.org(0x8000).emit(0xF3, 0x31, *w(0xF000), 0x3E, 0xFE, 0xED, 0x47, 0xED, 0x5E, 0xFB).label('loop').emit(
        0x76, 0x21, *w(0x7000), 0x34, 0x7E, 0xFE, 60, 0xCC, *w(ROOM), 0x3A, *w(0x7000), 0xCB, 0x3F, 0xE6, 15, 0xC6, 0x84, 0x32, *w(0x7001),
        0xCD, *w(P1), 0xCD, *w(WAIT), 0xCD, *w(P2), 0x3A, *w(0x7001), 0x32, *w(0x7002), 0x18, ('rel', 'loop'))
    for at, off in ((P1, 0), (P2, 0x20)):
        m.org(at).emit(0x3A, *w(0x7001), 0xC6, off, 0x6F, 0x26, 0x40, 0x3A, *w(0x7002), 0xC6, off, 0x5F, 0x16, 0x40, 0x06, 8).label('l%d' % at).emit(
            0xAF, 0x12, 0x36, 0xFF, 0x24, 0x14, 0x10, ('rel', 'l%d' % at), 0xC9)
    m.org(WAIT).emit(*_wait(wait), 0xC9)
    m.org(ROOM).emit(0x21, *w(0x4000), 0x11, *w(0x4001), 0x01, *w(0x17FF), 0x36, 0x11, 0xED, 0xB0, 0x06, 20).label('h').emit(
        0x76, 0x10, ('rel', 'h'), 0xC9)
    return m.done()


def _wait(n):
    return [0x0E, n, 0x06, 64, 0x10, 0xFE, 0x0D, 0x20, 0xF9] if n else []


def made_up_build(mem, wait=0, hide=0):
    """The parts as sprites 0 and 1. wait: loops before the second sprite is set; hide: frames after the new room's first before they go."""
    b = list(mem)
    w = lambda a: (a & 255, a >> 8)                                      # noqa: E731
    nr = lambda r, v: [0xED, 0x91, r, v]                                 # noqa: E731
    b[P1:P1 + 3], b[P2:P2 + 3], b[ROOM:ROOM + 3] = [0xC3, *w(0xA000)], [0xC3, *w(0xA080)], [0xC3, *w(0xA100)]
    m = hd._Asm(b)
    x = [0x3A, *w(0x7001), 0xD6, 0x80, 0x87, 0x87, 0x87, 0xC6, 32]           # (cell + 0x80) -> x + 32
    m.org(0xA000).emit(0x01, *w(0x303B), 0xAF, 0xED, 0x79, 0x21, *w(0xA200), 0x01, 0x5B, 0x00, 0xED, 0xB3, *nr(0x15, 1), *nr(0x34, 0), *x,
                       0xED, 0x92, 0x35, *nr(0x36, 64), *nr(0x37, 0), *nr(0x38, 0x80), 0xC9)
    m.org(0xA080).emit(*_wait(wait), *nr(0x34, 1), *x, 0xED, 0x92, 0x35, *nr(0x36, 72), *nr(0x37, 0), *nr(0x38, 0x80), 0xC9)
    gone = nr(0x34, 0) + nr(0x38, 0) + nr(0x34, 1) + nr(0x38, 0)
    fill = [0x21, *w(0x4000), 0x11, *w(0x4001), 0x01, *w(0x17FF), 0x36, 0x11, 0xED, 0xB0]
    m.org(0xA100).emit(*(gone if not hide else []), *fill, *([0x06, hide, 0x76, 0x10, 0xFD] if hide else []), *(gone if hide else []),
                       0x06, 20 - hide, 0x76, 0x10, 0xFD, 0xC9)
    for r in range(16):
        b[0xA200 + 16 * r:0xA210 + 16 * r] = [0xFF if r < 8 and c < 8 else 0xE3 for c in range(16)]
    return m.done()


def selfcheck():
    """Made-up builds of a figure in two parts: set together passes; the second set when the beam is past it, or in it, fails; the
    original as slow between its own two draws makes the same no fault; sprites left on the new room for 5 pictures fail."""
    from skoolkit.snapshot import write_snapshot
    from .machine import Machine
    from .rzx import write_rzx
    bad = []
    with tempfile.TemporaryDirectory() as t:
        for name, slow, wait, hide, want in (
                ('both at once', 0, 0, 0, []), ('the second after the beam', 0, 32, 0, ['apart']), ('the second in the beam', 0, 21, 0, ['half moved']),
                ('the original is as slow', 32, 0, 0, []), ('the old room\'s sprites left', 0, 0, 5, ['old room'])):
            mem = made_up_game(slow)
            z = os.path.join(t, 'g.z80')
            write_snapshot(z, mem[0x4000:], ['PC=32768', 'SP=61440'], ['iff=0'])
            m = Machine(z)
            frames = [(f, list(i)) for f, i in (m.frame() for _ in range(130))]
            rec = os.path.join(t, 'g.rzx')
            with open(z, 'rb') as fh:
                write_rzx(rec, [(fh.read(), frames)])
            o, b = hd.flat_original(mem), hd.flat_build(made_up_build(mem, wait, hide))
            r = check(b, hd.own_bytes(o, b), [rec], [(P1, P1 + 0x20), (P2, P2 + 0x20)], windows=1)
            if r['faults'] != want or not r['counts']['steps'] or not r['counts']['rooms built'] or (slow and not r['own']['apart'] + r['own']['half moved']):
                bad.append('%s: %s, want %s; %s' % (name, r['faults'], want, lines(r)))
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m nexclash.beamcheck', description='the beam check: what of the figures the television shows')
    ap.add_argument('z80')
    ap.add_argument('nex')
    ap.add_argument('--rzx', action='append', required=True)
    ap.add_argument('--notes', required=True, help='the game\'s notes, with a "%s" line' % wc.KEY)
    ap.add_argument('--windows', type=int, default=3, help='windows evenly over the recording, beside its biggest changes of the screen')
    ap.add_argument('--released', action='store_true', help='the build is the released one: faults only warn')
    a = ap.parse_args(argv)
    try:
        with open(a.notes, encoding='utf-8') as fh:
            ranges = wc.declared(fh.read())
        if not ranges:
            raise ValueError('name the code that draws the figures: a "%s" line in the notes' % wc.KEY)
        res = run_files(a.z80, a.nex, a.rzx, ranges, a.windows, lambda s: print('progress  : ' + s, file=sys.stderr, flush=True))
    except Exception as e:                       # noqa: BLE001 - a build the model cannot run is said, never a pass
        print('Beam check: not run: %s: %s' % (type(e).__name__, e))
        return 2
    print('\n'.join(lines(res, a.released)))
    return {'PASS': 0, 'FAULT': 0 if a.released else 1}.get(res['verdict'], 2)


if __name__ == '__main__':
    sys.exit(main())
