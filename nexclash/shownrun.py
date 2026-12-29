"""What the player SEES at every frame, original beside build, with the same keys: the screen on show (bank 7 while port 0x7FFD
bit 3 or NextReg 0x69 bit 6 says so), Layer 2 over it, and the sprites. One pair of runs serves the checks that read it: roomshown
(a room change shown half done) and hiddendots (scenery in front of a figure). No knowledge of a game."""
import os
import sys

import numpy as np

ROWS = np.array([(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(192)])
CELL_BYTES = ROWS[(np.arange(768) // 32) * 8 + np.arange(8)[:, None]] + np.arange(768) % 32     # [row, cell] -> bitmap byte
FRAMES = 1500                  # frames of play each side runs


def tools():
    here = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
    if here not in sys.path:
        sys.path.insert(0, here)
    import bulkmode
    return bulkmode


class Side:
    """One run: frame [n], passes [n], screens [n, 6912] (with Layer 2 laid over them, in the nearest Spectrum colours); the
    build's also sprites [n] = [(number, x, y, image)] on show, their clip window, and why: what the model does not show."""

    def __init__(self):
        self.frame, self.passes, self.raw, self.sprites, self.clip = [], [], [], [], []
        self.why, self.over = None, None

    def add(self, f, passes, sim, st=None, tap=None):
        """The picture at the end of frame f. st: the Next model of a build; tap: its sprites (bulkmode.SpriteTap)."""
        from . import bank128, hookdiff
        scr = bytes(bank128.shown_screen(sim, st))
        if st is not None:
            self.over = self.over or Over(st, tools().Layer2Tap(st))
            scr, why = self.over.look(scr)
            self.why = self.why or why
        if tap is not None:
            self.sprites.append([(k, x, y, image) for k, x, y, _, image in tap.shown()])
            self.clip.append(hookdiff.clip_box(tap.clip, st['nr'].get(0x15, 0)))
        self.frame.append(f)
        self.passes.append(passes)
        self.raw.append(scr)

    def done(self):
        if self.raw is None:
            return self
        self.frame, self.passes = np.array(self.frame, int), np.array(self.passes, int)
        self.screens = np.frombuffer(b''.join(self.raw), np.uint8).reshape(len(self.raw), 6912)
        self.raw = self.over = None
        return self

    def layer(self, k):
        """{(x, y): rgb} of the sprites on the paper at the k-th frame, later sprites on top"""
        x1, y1, x2, y2 = self.clip[k]
        return {(x + i, y + j): c for _, x, y, image in self.sprites[k] for (i, j), c in image.items()
                if x1 <= x + i <= x2 and y1 <= y + j <= y2}


def classes(screen):
    """6,912 bytes -> [768, 64] the colour 0-15 of each cell's dots"""
    a = np.frombuffer(screen, np.uint8)
    dots = np.unpackbits(a[CELL_BYTES].T.reshape(768, 8), axis=1).astype(bool)
    at = a[6144:6912, None]
    col = np.where(dots, at & 7, at >> 3 & 7) | (at & 0x40) >> 3
    return np.where(col == 8, 0, col)


def as_screen(col):
    """[768, 64] colours -> 6,912 bytes: ink the higher colour of a cell, paper the lower"""
    hi, lo = col.max(axis=1), col.min(axis=1)
    dots = np.packbits((col == hi[:, None]) & (hi != lo)[:, None], axis=1)
    out = np.zeros(6912, np.uint8)
    out[CELL_BYTES] = dots.T
    out[6144:] = hi & 7 | (lo & 7) << 3 | (np.where(hi & 7, hi, lo) & 8) << 3
    return out.tobytes()


class Over:
    """Layer 2 at a moment as colours over the paper, from bulkmode.Layer2Tap's registers and the Next model's pages"""

    def __init__(self, st, tap):
        self.st, self.tap, self.table, self.key = st, tap, None, None

    def look(self, screen):
        """-> (the screen with Layer 2 over it, why it is not known or None)"""
        nr, tap = self.st['nr'], self.tap
        tap.sync()
        if nr.get(0x6B, 0) & 0x80:
            return screen, 'the tilemap is on show'
        if not ((self.st.get('ports') or {}).get(0x123B, 0) & 2 or nr.get(0x69, 0) & 0x80):
            return screen, None
        if nr.get(0x70, 0) & 0x30 or (nr.get(0x15, 0) >> 2 & 7) not in (0, 1, 3):
            return screen, 'Layer 2 at another resolution, or under the ULA'
        off, trans = (nr.get(0x70, 0) & 15) << 4, nr.get(0x14, 0xE3)
        key = off, trans, tuple(tap.pal9)
        if key != self.key:
            self.key = key
            v = np.array(tap.pal9)[(np.arange(256) + off) & 255]
            rgb = np.stack([v >> 6 & 7, v >> 3 & 7, v & 7], axis=1)
            on = rgb >= 3
            col = on[:, 1] * 4 + on[:, 0] * 2 + on[:, 2] + 8 * ((rgb.max(axis=1) >= 6) & on.any(axis=1))
            self.table = np.where(v >> 1 == trans, 255, col).astype(np.uint8)
        pages, bank = self.st.get('pages') or {}, nr.get(0x12, 8) & 0x7F
        pic = np.frombuffer(b''.join(bytes(pages.get(2 * bank + k) or bytes(8192)) for k in range(6)), np.uint8).reshape(192, 256)
        sx, sy = nr.get(0x16, 0), nr.get(0x17, 0) % 192
        if sx or sy:
            pic = np.roll(pic, (-sy, -sx), (0, 1))
        got = np.full((192, 256), 255, np.uint8)
        x1, x2, y1, y2 = tap.clip
        got[y1:y2 + 1, x1:x2 + 1] = self.table[pic[y1:y2 + 1, x1:x2 + 1]]
        got = got.reshape(24, 8, 32, 8).swapaxes(1, 2).reshape(768, 64)
        under = classes(screen) if not nr.get(0x68, 0) & 0x80 else np.zeros((768, 64), np.uint8)
        return as_screen(np.where(got == 255, under, got)), None


def _side(sim, st, tap, last, first, at, sched, way, opens, phase, over):
    from . import pacerun
    bm, s = tools(), Side()
    played = bm.RouteKeys(way, sched) if way else None
    rows = list(played.start) if played else list(sched)

    def on_frame(f, counts):
        n = counts.get(at, 0) if at is not None else 0
        if played:
            rows[:] = played.rows(f, n, opens)
        if f >= first:
            s.add(f, n, sim, st, tap)
        return over(f, n)
    pacerun.run(sim, last, [at] if at is not None else (), rows, st=st, phase=phase, on_frame=on_frame)
    return s.done()


def by_frame(recording, frames):
    """The recording's keys frame by frame, for a game without a pass address -> [(first, last, keys)]; a key is held on over the
    frames between two reads of it."""
    from . import recorded
    got = recorded.read(str(recording), 0xFFFF, frames=frames)['keys']        # not-address: never run, only the keys are wanted
    out, down = [], {}
    for f in sorted(got):
        for k in got[f]:
            if k in down and f - down[k][1] <= 6:
                down[k][1] = f
            else:
                down[k] = [f, f]
                out.append((down[k], k))
    return [(a, b + 2, [k]) for (a, b), k in out]


def both(snapshot, build, start='', held=None, at=None, recording=None, frames=FRAMES):
    """-> (the original's Side, the build's Side, how the keys were given). at: the `Pace pass` address or None."""
    from skoolkit.snapshot import Snapshot
    from . import pacerun
    from .simrun import parse_keys
    bm = tools()
    at = pacerun.addr(at) if isinstance(at, str) else at
    snap = Snapshot.get(str(snapshot))
    if recording and at is not None and not start:
        from . import recorded
        start = recorded.inputs(recorded.read(str(recording), at))['start'] or ''
    start = pacerun.start_keys(start)
    after = max([(b if b is not None else a) + 1 for a, b, _ in parse_keys(start)] or [0])
    way, why = bm.look_route(recording, start, at) if recording else (None, 'no recording')
    sched = pacerun.schedule(start, [] if way else pacerun.default_held(None) if held is None else held, after)
    if recording and not way and at is None and not start:
        sched = by_frame(recording, frames)
        why = 'the recording by frames: no pass address'
    opens = after
    if way and way['start']:
        from . import recorded
        opens = recorded.gate(way['start'])
    first, last = max(after - 50, 0), max(after, opens) + frames
    sim = pacerun.original_sim(snapshot, allow128=True)[0]
    orig = _side(sim, None, None, last, first, at, sched, way, opens, snap.tstates, lambda f, n: False)
    most = int(orig.passes.max()) if len(orig.passes) else 0
    sim, st, tap = bm.booted(build, snap.pc)
    made = _side(sim, st, tap, last * 2 if at is not None else last, first, at, sched, way, opens, snap.tstates,
                 lambda f, n: f >= last and (n >= most or f >= last + last // 2))
    return orig, made, "the recording's keys by passes" if way else 'fixed keys (%s)' % why


def selfcheck():
    """-> failures: a screen painted on Layer 2, over the paper, scrolled, clipped or see-through, looks as it should; planted: Layer 2 off"""
    bad, rng = [], np.random.RandomState(9)
    a, b = np.zeros(6912, np.uint8), np.zeros(6912, np.uint8)
    for s, cols in ((a, (0x46, 0x05, 0x38)), (b, (0x02, 0x44))):
        s[:6144] = rng.randint(1, 255, 6144)
        s[6144:] = rng.choice(cols, 768)
    a, b = a.tobytes(), b.tobytes()
    index = np.array([(c & 2 and 1) * (7 if c & 8 else 5) << 5 | (c & 4 and 1) * (7 if c & 8 else 5) << 2 | (c & 1) * (3 if c & 8 else 2) for c in range(16)], np.uint8)
    pic = index[classes(a)].reshape(24, 32, 8, 8).swapaxes(1, 2).reshape(192, 256).copy()

    def go(pic, nr=(), **tap):
        flat = pic.tobytes()
        st = dict(nr={0x69: 0x80, 0x12: 9, 0x14: 0xE3, **dict(nr)}, nrlog=[], ports={}, pages={18 + k: flat[k * 8192:k * 8192 + 8192] for k in range(6)})
        t = tools().Layer2Tap(st)
        for k, v in tap.items():
            setattr(t, k, v)
        scr, why = Over(st, t).look(b)
        return why or classes(scr)
    same = lambda x, y: not isinstance(x, str) and bool((x == y).all())
    half = pic.copy()
    half[:, 128:] = 0xE3
    want = classes(a).copy()
    right = np.arange(768) % 32 >= 16
    want[right] = classes(b)[right]
    for what, got, ok in (('shown', go(pic), classes(a)), ('off', go(pic, {0x69: 0}), classes(b)), ('see-through on the right', go(half), want),
                          ('scrolled', go(np.roll(pic, (24, 40), (0, 1)), {0x16: 40, 0x17: 24}), classes(a)),
                          ('clipped on the right', go(pic, clip=[0, 127, 0, 191]), want)):
        if not same(got, ok):
            bad.append('shownrun: Layer 2 %s: not as the player sees it (%s)' % (what, got if isinstance(got, str) else 'colours'))
    if same(go(pic, {0x69: 0}), classes(a)) or not isinstance(go(pic, {0x70: 0x10}), str) or not isinstance(go(pic, {0x6B: 0x80}), str):
        bad.append('shownrun: Layer 2 off, another resolution or the tilemap is read as the picture')
    return bad
