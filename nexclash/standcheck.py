"""`python -m nexclash.standcheck ORIGINAL.z80 BUILD.nex --rzx REC.rzx [--windows N] [--at FRAME+COUNT,..] [--out DIR] [--json F]` -
sprites left on, or wrongly off: original and build side by side, at every frame, where the game clears, wipes, opens a box, dies,
changes level or leaves the converted part. It needs no line in the notes and knows nothing of the build: only the ORIGINAL's screen judges.

- `left over`: a sprite that has not changed for SETTLE frames stands on, and what the original had under it is gone there (a box, a text,
  a cleared screen: under KEPT of its lit or its dark dots are left); or a sprite with nothing of a figure under it; or a sprite over dots the original
  sets in cells whose ink is their paper (a bat that slides under a black panel).
- `hidden`: dots the original shows and the build does not, with no sprite on them, half of them or more where a sprite stood up to
  STOOD frames ago: the figure went, and in the original it stands.
A fault lasts HOLD frames, or two passes of the game (measured: how often the sprites change) where that is longer; 3 frames to that is
counted as brief. windowcheck (which needs the plotters named) says pixel by pixel whose dots they were; this one finds the place.

How. One fast replay finds the frames where most of the picture changes; of those that end in pictures unlike each other N windows (BEFORE
to AFTER frames round each) are cut out and played as windowcheck plays: the original by the recording, the build locked to its game points.

A window with a fault is played again from EARLIER frames before: what is not seen again there is only counted (the build began in mid game).

Under half of the frames judged and nothing found: NOT JUDGED, never a pass. Not judged, and counted: frames the build could not follow, a hook that does not return for whole frames, Layer 2 and the tilemap,
frames where the two sides show other pictures altogether. Not seen: what the recording does not reach; a figure that was never a sprite in
its window; colours; a figure kept on the ULA as well whose sprite goes (the player still sees it). Two figures drawn with one solid shape
that change only inside look unchanged when the build's sprite has the same dots: under SHARE of a figure is not said.

STATE: a warning or a stop, as docs/fault_classes.json says (class A-WINDOW, with the day it is decided on again): a stop when the false
alarms on good released games are gone (the numbers: docs/CHECKS.md). Until then a new build with a fault, or not judged, asks for a notes line:

  - Windows seen: <frame or picture of each window looked at and what it shows, or why the game has none, 5 words or more>

For a fault the line names a frame of it (`frames 5280-5310: ...`); a line answers the window gate (windowcheck) too. Released games at risk are in
docs/stand_open.json: said, never a failure."""
import argparse
import collections
import hashlib
import json
import os
import re
import sys
import tempfile
import zlib

import numpy as np

from . import hookdiff as hd
from . import windowcheck as wc

SEEN = '- Windows seen:'
OPEN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'stand_open.json')

ROWS = np.array([(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(192)])
COLS = ROWS[:, None] + np.arange(32)[None, :]
BUILD, SPREAD, BEFORE, AFTER, WINDOWS = 8, 4, 60, 100, 8
HOLD, SETTLE, SMALL, KEPT = 10, 3, 24, 0.35
SHARE, PART, OTHER, STOOD, EARLIER, ENOUGH = 0.3, 160, 120, 60, 170, 0.5


def dots(scr):
    """6,912 bytes -> [192, 256] bool: the dots that show (ink set and unlike its paper)"""
    s = np.frombuffer(scr, np.uint8)
    at = s[6144:].reshape(24, 32)
    seen = ((at ^ (at >> 3)) & 7 != 0).repeat(8, 0).repeat(8, 1)
    return np.unpackbits(s[COLS], axis=1).astype(bool) & seen


def unseen(scr):
    """[192, 256] bool: dots that are set and do not show, their cell's ink being its paper"""
    s = np.frombuffer(scr, np.uint8)
    return np.unpackbits(s[COLS], axis=1).astype(bool) & ~dots(scr)


def play(b, own, path, boot, short=None):
    """One recording through both sides -> ([None at a start, else (frame, original's screen, build's, sprites, why not judged)], frames,
    those lost, windowcheck's shorter steps for a second run)"""
    from . import simrun
    out, info, shorter = [], {}, {}

    def segment(start, log, run):
        (ram, o7), regs, scr = start
        b.restore(boot)
        wc._put_screen(b, scr, o7)
        run.sync(((ram, o7), regs), regs=True)
        for a in b.sprites.attrs:
            a[3] &= 0x7F
        out.append(None)
        at = {id(e): k for k, e in enumerate(log)}
        rows = [(e['frame'], e['scr'], None, None, 'not run') for e in log]

        def on_frame(e, pic):
            rows[at[id(e)]] = apart((e['frame'], e['scr'], pic[0], bits(pic[1], b.sprites), pic[2]))
        run.run_build(log, on_frame=on_frame, info=info)
        out.extend(rows)
        for k in run.sites:
            a = run.shorter().get(k)
            shorter[k] = a if shorter.get(k, a) == a else None
    h = wc.Original(lambda o: wc.Run(o, b, own, short), (), segment)
    n = simrun.play_rzx(path, h, keep_snapshots='auto')
    h.finish()
    return out, n, len(info.get('lost', ())), {k: a for k, a in shorter.items() if a is not None}


def whole(b, own, path, boot):
    """play(), again with shorter steps where hooked routines kept frames from sight -> (rows, frames, lost)"""
    rows, n, lost, short = play(b, own, path, boot)
    if short and sum(1 for r in rows if r) < 0.98 * n:
        rows, n, lost, _ = play(b, own, path, boot, short)
    return rows, n, lost


def look(scr):
    """cells as numbers: what each of the 768 looks like"""
    s = np.frombuffer(scr, np.uint8)
    g = dots(scr).reshape(24, 8, 32, 8).swapaxes(1, 2).reshape(768, 64)
    return np.packbits(g, axis=1).copy().view(np.uint64)[:, 0], s[6144:].copy()


def shown(mem):
    """The 6,912 bytes on show: a 128K game's second screen while its paging says so"""
    if hasattr(mem, 'banks'):
        return bytes(mem.banks[7 if mem.o7ffd & 8 else 5][:6912])
    return bytes(mem.memory[1][:6912]) if hasattr(mem, 'memory') else bytes(mem[0x4000:0x5B00])


def sample(path, windows=WINDOWS):
    """The recording's biggest changes of the picture, unlike each other -> [(first frame, frames, why)]"""
    from . import rzx as RZ
    past, seen, n = collections.deque(maxlen=BUILD // SPREAD + 1), [], [0]

    def on_frame(f, mem):
        n[0] += 1
        if f % SPREAD:
            return
        scr = shown(mem)
        if past and scr != past[0]:
            a, b = look(past[0]), look(scr)
            k = int(((a[0] != b[0]) | (a[1] != b[1])).sum())
            if k >= 72:
                if seen and f - seen[-1][2] <= 2 * BUILD and f - seen[-1][4] <= 2 * (BEFORE + AFTER):      # a picture that always moves: many changes, not one
                    if k > seen[-1][0]:
                        seen[-1][:2] = [k, f]
                    seen[-1][2:4] = [f, b]
                else:
                    seen.append([k, f, f, b, f])
        past.append(scr)
    RZ.scan(path, on_frame)
    picks = []
    left = [e for e in seen if e[1] > 20]
    if left:
        L = np.stack([e[3][0] for e in left])
        far = np.array([min(e[0], 768) for e in left], float)
        while len(picks) < windows and far.max() > 0:
            k = int(far.argmax())
            picks.append(left[k])
            far = np.minimum(far, (L != L[k]).sum(axis=1))
            f0 = left[k][1]
            for j, e in enumerate(left):
                if abs(e[1] - f0) < BEFORE:
                    far[j] = 0
    out = []
    for k, f in sorted((e[:2] for e in picks), key=lambda e: e[1]):
        a = max(1, f - BEFORE)
        out.append((a, min(f + AFTER, n[0]) - a, 'frame %d: %d cells change' % (f, k)))
    return out


def comps(mask):
    """connected regions of cells-ish -> [(px, x0, y0, x1, y1)] of a [192, 256] mask, joined over 1 dot"""
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return []
    return [(len(g),) + hd.box(g) for g in hd.groups(zip(xs.tolist(), ys.tolist()))]


def bits(layer, sprites=None):
    """sprites {(x, y): n} -> [192, 256]: 0 where none is, else a number for the sprite's picture (its pattern and how it is turned)"""
    S = np.zeros((192, 256), np.uint32)
    if layer:
        p = np.array([(x, y, n) for (x, y), n in layer.items() if 0 <= x < 256 and 0 <= y < 192], int).reshape(-1, 3)
        sign = np.ones(129, np.uint32)
        for n in set(p[:, 2].tolist()) if sprites else ():
            a = sprites.attrs[n]
            k = (a[3] & 63) << 8
            sign[n] = zlib.crc32(bytes(a[2:5]) + bytes(sprites.pattern[k:k + 256])) | 1
        S[p[:, 1], p[:, 0]] = sign[p[:, 2]]
    return S


def cell(m):
    return m.reshape(24, 8, 32, 8).any(axis=(1, 3))


def count(m):
    """dots in each half cell (4 lines): a box's edge need not lie on a cell's"""
    return m.reshape(48, 4, 32, 8).sum(axis=(1, 3))


def big(c):
    return c.repeat(8, 0).repeat(8, 1)


def apart(r):
    """A frame at which the two sides show wholly other pictures is not judged"""
    if r[4] or cell((dots(r[1]) ^ dots(r[2])) & (r[3] == 0)).sum() <= OTHER:
        return r
    return r[:4] + ('another picture',)


class Figures:
    """The connected figures of a sprite layer, kept while it does not change"""
    key = got = None

    def of(self, S):
        k = S.tobytes()
        if k != self.key:
            ys, xs = np.nonzero(S)
            out = []
            for g in hd.groups(zip(xs.tolist(), ys.tolist())) if len(xs) else ():
                m = np.zeros((192, 256), bool)
                q = np.array(g)
                m[q[:, 1], q[:, 0]] = True
                x0, y0, x1, y1 = hd.box(g)
                out.append((len(g), np.s_[y0:y1 + 1, x0:x1 + 1], m[y0:y1 + 1, x0:x1 + 1], np.s_[max(y0 - 3, 0):y1 + 4, max(x0 - 3, 0):x1 + 4]))
            self.key, self.got = k, out
        return self.got


def habit(rows):
    """How this build shows its figures -> (does it take them off the screen's own picture, frames of a pass)"""
    figs, off, on, last, gaps, run = Figures(), 0, 0, None, collections.Counter(), 0
    for r in rows:
        if r is None or r[4]:
            last = None
            continue
        O, B, S = dots(r[1]), dots(r[2]), r[3]
        for px, box, m, _ in figs.of(S != 0):
            if px >= SMALL:
                on += 1
                off += int(((O[box] != B[box]) & m).sum()) >= 6
        run += 1
        if last is not None and (S != last).any():
            gaps[min(run, 12)] += 1
            run = 0
        last = S
    n, half = sum(gaps.values()), 0
    step = 1
    for k in sorted(gaps):
        half += gaps[k]
        if half * 2 >= n:
            step = k
            break
    return on >= 50 and off >= 0.9 * on, step


class Judge:
    def __init__(self, off=False, hold=HOLD):
        self.off, self.hold, self.faults, self.brief, self.figs = off, hold, [], [], Figures()
        self.open = {'left over': [], 'hidden': []}
        self.reset()

    def reset(self):
        self.close_all()
        self.open = {'left over': [], 'hidden': []}
        self.S, self.age, self.ref = np.zeros((192, 256), np.uint32), np.zeros((24, 32), int), np.zeros((192, 256), bool)
        self.stood = np.full((192, 256), -10 ** 6)
        self.n = 0

    def add(self, frame, o, b, S):
        self.n += 1
        O, B = dots(o), dots(b)
        moved, self.S = cell(S != self.S), S
        S = S != 0
        self.age = np.where(moved, 0, self.age + 1)
        self.ref = np.where(big(self.age <= SETTLE), O, self.ref)
        lit, dark = self.ref & S, ~self.ref & S
        nl, nd = count(lit), count(dark)
        gone = ((nl >= 4) & (count(lit & O) < KEPT * nl)) | ((nd >= 4) & (nl >= 2) & (count(dark & ~O) < KEPT * nd))
        dark = S & unseen(o)
        left, out = S & gone.repeat(4, 0).repeat(8, 1), np.zeros_like(S)
        for px, box, m, wide in self.figs.of(S):
            if px < SMALL:
                continue
            n, u = int((left[box] & m).sum()), O[box][m]
            if int((dark[box] & m).sum()) >= SMALL:             # drawn in the original too, black on black: not seen there
                out[box] |= dark[box] & m
            if n >= max(SMALL, SHARE * px) or n >= PART:
                out[box] |= left[box] & m
            if not u.any() or u.all() and O[wide].mean() > 0.97 or self.off and not ((O[box] != B[box]) & m).any():
                out[box] |= m                                   # nothing of a figure in the original's picture there
        self.track('left over', out, frame, (o, b, S))
        self.stood[S] = self.n
        lately = self.n - self.stood <= STOOD
        miss = O & ~B & ~S                                      # only where a sprite stood lately: the build knows that figure
        self.track('hidden', big(cell(miss & lately)) & miss, frame, (o, b, S), lately)

    def track(self, kind, mask, frame, pic, lately=None):
        was, now = self.open[kind], []
        for c in comps(mask):
            if c[0] < SMALL or c[3] - c[1] < 3 or c[4] - c[2] < 3:
                continue
            if lately is not None:
                box = np.s_[c[2]:c[4] + 1, c[1]:c[3] + 1]
                if (mask[box] & lately[box]).sum() * 2 < mask[box].sum():
                    continue
            near = [w for w in was if w['now'][0] - 8 <= c[3] and c[1] <= w['now'][2] + 8 and w['now'][1] - 8 <= c[4] and c[2] <= w['now'][3] + 8]
            if near:
                w = min(near, key=lambda w: w['frame'])
                if any(w is x for x in now):
                    w['px'] = max(w['px'], c[0])
                    continue
            else:
                w = {'kind': kind, 'frame': frame, 'seen': 0, 'px': 0, 'at': self.n}
            w['now'] = c[1:]
            w['seen'] += 1
            w['last'] = frame
            if c[0] > w['px']:
                w.update(px=c[0], box=c[1:], pic=pic, best=frame)
            now.append(w)
        for w in was:
            if not any(w is x for x in now):
                self.close(w)
        self.open[kind] = now

    def close(self, w, end=False):
        w['end'] = end
        (self.faults if w['seen'] >= self.hold else self.brief if w['seen'] >= 3 else []).append(w)

    def close_all(self):
        for v in self.open.values():
            for w in v:
                self.close(w, True)


def judged(played, first_of=0):
    """[(recording, first frame, rows)] -> result dict without the windows (first_of: only those from there on are judged)"""
    res = {'faults': [], 'brief': 0, 'judged': 0, 'why': collections.Counter()}
    off, res['pass'] = habit([r for _, _, rows in played for r in [None] + rows])
    for path, first, rows in played[first_of:]:
        j = Judge(off, max(HOLD, 2 * res['pass'] + 2))
        for r in rows:
            if r is None or r[4]:
                j.reset()
                if r:
                    res['why'][r[4]] += 1
                continue
            res['judged'] += 1
            j.add(r[0] + first, *r[1:4])
        j.close_all()
        res['faults'] += [dict(f, rzx=os.path.basename(path)) for f in j.faults]
        res['brief'] += len(j.brief)
    res['verdict'] = 'FAULT' if res['faults'] else 'PASS' if res['judged'] else 'NOT JUDGED'
    return res


def check(z80, nex, rzxs, windows=WINDOWS, at=()):
    """-> result dict over the windows of each recording (at: [(frame, frames)] instead of the sample)"""
    from . import rzx as RZ
    o, b, _ = hd.start_sides(z80, nex)
    own, boot, played, seen, total = hd.own_bytes(o, b), b.save(), [], [], 0
    with tempfile.TemporaryDirectory() as t:
        for path in rzxs:
            for a, n, why in [(a, n, 'given') for a, n in at] or sample(path, windows):
                part = os.path.join(t, 'w.rzx')
                try:
                    RZ.cut(path, a, n, part)
                    rows, m, lost = whole(b, own, part, boot)
                except Exception as e:                       # noqa: BLE001 - a window that cannot be played is said, never a pass
                    seen.append((a, n, why, 'not judged: %s' % e))
                    continue
                seen.append((a, n, why, '%d of %d frames run, %d lost' % (sum(1 for r in rows if r and not r[4]), m, lost)))
                total += m
                played.append((path, a, rows))
        res = dict(judged(played), windows=seen, frames=total)
        res['unsure'] = 0
        if res['faults'] and not at:                         # a build that begins in mid game may lack a figure's record: again from an earlier start
            again = []
            for path, a, n in sorted({(p, a, len(rows)) for p, a, rows in played for f in res['faults'] if f['rzx'] == os.path.basename(p) and a <= f['frame'] <= a + len(rows)}):
                first, part = max(1, a - EARLIER), os.path.join(t, 'w.rzx')
                RZ.cut(path, first, n + a - first, part)
                again.append((path, first, whole(b, own, part, boot)[0]))
            reached = {(os.path.basename(p), first + x[0]) for p, first, rows in again for x in rows if x and not x[4]}
            both = [f for f in res['faults'] if (f['rzx'], f['best']) not in reached or any(same(f, g) for g in judged(played + again, len(played))['faults'])]
            res['unsure'] = len(res['faults']) - len(both)
            res.update(faults=both, verdict='FAULT' if both else 'PASS')
    if not res['faults'] and res['judged'] < ENOUGH * total:
        res['verdict'] = 'NOT JUDGED'                        # quiet over a few frames is no pass
    return res


def same(f, g):
    """One fault seen from two starts: its kind, recording, time and place"""
    a, b = f['box'], g['box']
    return (f['kind'], f['rzx']) == (g['kind'], g['rzx']) and f['frame'] <= g['last'] and g['frame'] <= f['last'] and (
        a[0] - 8 <= b[2] and b[0] <= a[2] + 8 and a[1] - 8 <= b[3] and b[1] <= a[3] + 8)


def pictures(res, out):
    from PIL import Image
    os.makedirs(out, exist_ok=True)
    for k, f in enumerate(res['faults'][:16]):
        o, b, S = f['pic']
        im = np.zeros((192, 520, 3), np.uint8)
        for x, s, spr in ((0, o, None), (264, b, S)):
            d = dots(s)
            c = np.where(d[..., None], 200, 30).repeat(3, 2).astype(np.uint8)
            if spr is not None:
                c[spr] = (255, 160, 0)
            im[:, x:x + 256] = c
            x0, y0, x1, y1 = f['box']
            im[y0, x + x0:x + x1 + 1] = im[y1, x + x0:x + x1 + 1] = (255, 0, 255)
            im[y0:y1 + 1, x + x0] = im[y0:y1 + 1, x + x1] = (255, 0, 255)
        Image.fromarray(im).resize((1040, 384), 0).save(os.path.join(out, '%02d_%s_%d.png' % (k, f['kind'].replace(' ', ''), f['best'])))


def lines(res):
    out = ['  window at %d, %d frames (%s): %s' % tuple(w) for w in res['windows']]
    for f in res['faults']:
        out.append('  %s: frames %d to %d%s, %d dots at x %d-%d, y %d-%d (%s)' % (
            f['kind'], f['frame'], f['last'], ' (the end of the window)' if f['end'] else '', f['px'], f['box'][0], f['box'][2], f['box'][1], f['box'][3], f['rzx']))
    why = ', '.join('%s %d' % x for x in sorted(res['why'].items()))
    return out + ['Sprites left on or off: %s: %d fault(s), %d brief, %d of %d frames judged in %d window(s)%s' % (
        res['verdict'], len(res['faults']), res['brief'], res['judged'], res['frames'], len(res['windows']), ' (not judged: %s)' % (why or res.get('reason')) if why or res.get('reason') else '')
            + ('; %d more not seen again from an earlier start' % res['unsure'] if res.get('unsure') else '')]


def known_open(slug, path=OPEN):
    """The released game's entry in the open list, or None"""
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)['games'].get(slug)
    except (OSError, ValueError, KeyError):
        return None


def state(reg=None, by='nexclash/standcheck.py'):
    """(is a fault of the check `by` a stop?, the day that is decided on again) as docs/fault_classes.json says, the one place for it"""
    from . import findings
    for cls in (findings.register() if reg is None else reg).values():
        for c in findings.checks(cls):
            if c['by'] == by:
                return c['state'] == 'strict', c.get('strict_from')
    return False, None


def seen(notes):
    """The notes' `- Windows seen:` lines -> (their text, '' when no line has 5 words; the frames named [(first, last)])"""
    said = [x.strip()[len(SEEN):].strip() for x in notes.splitlines() if x.strip().startswith(SEEN)]
    said = [x for x in said if len(x.split()) >= 5]
    return ' / '.join(said), [(int(a or c), int(b or c)) for x in said for a, b, c in re.findall(r'\b(\d+) ?(?:-|to) ?(\d+)\b|\b(\d+)\b', x)]


def asks(res, notes):
    """What a new build's result still asks of the notes -> the line to write, or None. res None: no result."""
    text, frames = seen(notes)
    if res and res['verdict'] == 'FAULT':
        left = [f for f in res['faults'] if not any(a <= f['last'] + HOLD and b >= f['frame'] - HOLD for a, b in frames)]
        return left and ('look at the pictures in look/stand: cure the fault, or write `%s frames %s: <what stands there and why it is right>` (a frame of each: %s)' % (
            SEEN, '%d-%d' % (left[0]['frame'], left[0]['last']), ', '.join(str(f['frame']) for f in left[:12]))) or None
    return None if text or res and res['verdict'] == 'PASS' else (
        'look at each window, wipe, death and level change yourself and write `%s <frame or picture of each and what it shows, or why the game has none>`' % SEEN)


def same_build(path, nex):
    """A kept result (--json) -> its dict when it is of this build, else None"""
    try:
        with open(path, encoding='utf-8') as f:
            res = json.load(f)
        return res if res.get('build') == md5(nex) else None
    except (OSError, ValueError):
        return None


def md5(path):
    with open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def step(res, slug, released, notes='', strict=None, path=OPEN):
    """The precheck's row -> ('PASS' / 'WARN' / 'TO WRITE' / 'FAIL', text). strict: state()"""
    said, ask = lines(res)[-1], asks(res, notes)
    if res['verdict'] == 'PASS':
        return 'PASS', said
    if res['verdict'] == 'FAULT':
        f = res['faults'][0]
        said += '; first: %s at frame %d, x %d-%d, y %d-%d (look/stand)' % (f['kind'], f['frame'], f['box'][0], f['box'][2], f['box'][1], f['box'][3])
        known = known_open(slug, path)
        if released:
            return 'WARN', said + ('; known open since %s' % known['since'] if known else '; a released game: cure it in the next version')
    if not ask or released:
        return 'WARN', said + ('; the notes say: %s' % seen(notes)[0][:200] if seen(notes)[0] else '; a released game: look at its windows in the next version')
    stop, day = state() if strict is None else strict
    if res['verdict'] == 'FAULT' and stop:
        return 'FAIL', '%s; %s' % (said, ask)
    return 'TO WRITE', '%s; %s%s' % (said, ask, ' (no stop before %s)' % day if res['verdict'] == 'FAULT' and day else '')


# ------------------------------------------------------------------ the self-check

def selfcheck():
    """windowcheck's made-up game (a box over half a figure): the build that clips the sprite is quiet, the one that leaves it and the one that
    hides it are found, each as its own fault; a run that ends before the box is quiet; the row's words for each state -> [problem]"""
    from skoolkit.snapshot import write_snapshot
    from .machine import Machine
    from .rzx import write_rzx
    bad, got = [], {}
    mem = wc.made_up_game()
    with tempfile.TemporaryDirectory() as t:
        z = os.path.join(t, 'g.z80')
        write_snapshot(z, mem[0x4000:], ['PC=32768', 'SP=61440'], ['iff=0'])
        m = Machine(z)
        frames = [(f, list(i)) for f, i in (m.frame() for _ in range(70))]
        with open(z, 'rb') as fh:
            write_rzx(z[:-3] + 'rzx', [(fh.read(), frames)])

        def run(window, stop=None):
            o, b = hd.flat_original(mem), hd.flat_build(wc.made_up_build(mem, window))
            rows, _, _ = whole(b, hd.own_bytes(o, b), z[:-3] + 'rzx', b.save())
            return judged([('g', 0, rows[:stop])])
        for window, kind in (('clip', None), ('leave', 'left over'), ('hide', 'hidden')):
            got[window] = r = run(window)
            kinds = {f['kind'] for f in r['faults']}
            if kinds != ({kind} if kind else set()) or r['verdict'] != ('FAULT' if kind else 'PASS'):
                bad.append('%s at the box: %s %s, want %s' % (window, r['verdict'], sorted(kinds), kind))
        if run('leave', 15)['faults']:
            bad.append('a fault before the box came')
    for res in got.values():
        res.update(json.loads(json.dumps(dict(windows=[(1, 70, 'made up', 'run')], frames=res['judged']))))       # as the runner reads it
    none = dict(got['clip'], judged=0, verdict='NOT JUDGED')
    lost = os.path.join(os.path.dirname(OPEN), 'no such list')
    at, soft, hard = got['leave']['faults'][0]['frame'], (False, '2027-01-15'), (True, None)
    line = SEEN + ' frames %d-%d: '
    told, other = line % (at, at + 5) + 'the box is drawn over him in the original as well', line % (at + 500, at + 505) + 'the box is drawn over him in the original as well'
    for what, args, want in (
            ('good', (got['clip'], 'x', False, '', hard), 'PASS'), ('new, a warning', (got['leave'], 'x', False, '', soft), 'TO WRITE'),
            ('new, strict', (got['leave'], 'x', False, '', hard), 'FAIL'), ('new, its frame named', (got['leave'], 'x', False, told, hard), 'WARN'),
            ('new, another frame named', (got['leave'], 'x', False, other, soft), 'TO WRITE'), ('new, no reason', (got['leave'], 'x', False, line % (at, at) + 'fine', soft), 'TO WRITE'),
            ('released, strict', (got['leave'], 'x', True, '', hard), 'WARN'), ('nothing judged', (none, 'x', False, '', hard), 'TO WRITE'),
            ('nothing judged, a line', (none, 'x', False, other, hard), 'WARN'), ('nothing judged, released', (none, 'x', True, '', hard), 'WARN')):
        row = step(*args, path=lost)
        if row[0] != want:
            bad.append('the row, %s: %s' % (what, row))
    if state({'A': {'enforced_by': [{'by': 'nexclash/standcheck.py', 'state': 'strict'}]}}) != hard or state({}) != (False, None) or state()[1] is None and not state()[0]:
        bad.append('docs/fault_classes.json does not say what this check is: %s' % (state(),))

    class Shadow:                                            # a 128K game that shows its second screen
        o7ffd, banks = 8, {5: bytes(16384), 7: b'\x01' * 16384}
    if shown(Shadow) != b'\x01' * 6912 or shown(bytes(65536)) != bytes(6912):
        bad.append('the sample does not read the screen on show')
    try:
        with open(OPEN, encoding='utf-8') as f:
            for g, e in json.load(f)['games'].items():
                if not all(e.get(k) for k in ('since', 'md5', 'frames', 'what')):
                    bad.append('docs/stand_open.json, %s: since, md5, frames and what are needed' % g)
    except (OSError, ValueError, KeyError) as e:
        bad.append('docs/stand_open.json: %s' % e)
    return bad


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m nexclash.standcheck', description=__doc__.split('\n\n')[0])
    p.add_argument('z80', nargs='?')
    p.add_argument('nex', nargs='?')
    p.add_argument('--rzx', action='append', default=[])
    p.add_argument('--windows', type=int, default=WINDOWS)
    p.add_argument('--at', default='', help='FRAME+COUNT,..: these windows of the recording')
    p.add_argument('--out', help='pictures: the original | the build, its sprites orange')
    p.add_argument('--json')
    p.add_argument('--selfcheck', action='store_true')
    a = p.parse_args(argv)
    if a.selfcheck:
        bad = selfcheck()
        print('\n'.join(bad) or 'standcheck: OK')
        return int(bool(bad))
    if not (a.z80 and a.nex and a.rzx):
        p.error('give the original, the build and --rzx')
    res = check(a.z80, a.nex, a.rzx, a.windows, [tuple(int(x) for x in w.split('+')) for w in a.at.split(',') if w])
    print('\n'.join(lines(res)))
    if a.out:
        pictures(res, a.out)
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f:
            json.dump(dict(res, build=md5(a.nex), faults=[{k: v for k, v in x.items() if k != 'pic'} for x in res['faults']]), f, indent=1)
    return {'PASS': 0, 'FAULT': 1}.get(res['verdict'], 2)


if __name__ == '__main__':
    sys.exit(main())
