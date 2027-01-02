"""Design check step "list": a design that takes its figures from a list the game holds must find every figure in it. A list may hold
only what CHANGES: a figure that stands still then has no entry, and sprites made from that list alone lose it.

Without the field, a design with "draws" and a "proof" (or "loop") takes the draws as its list: every figure standing on the shown
screen must have been drawn in that pass, else CANNOT SAY. The optional design.json field "list":
    "at": "0x9000"                          where the design reads the list
    "first": "0xA001", "size": 5, "count": "peek(0xA000)"      the entries; in every field below ix is the entry's address
    "x": "peek(ix + 3)", "y": "peek(ix + 2)"                   the figure's screen dot, top left
    "when": "peek(ix + 4) == 0"             optional: the entry gives a sprite
    "near": 8                               optional: dots an entry may be off the figure
    "kept": {"x": .., "y": .., "width": .., "lines": .., "when": ..}
          optional, for a design that keeps a figure until the game writes over its place again: the dots each entry's copy or restore
          writes. A kept figure half or more inside one (its size: what its own entry wrote) is dropped, then the entry's own figure is kept.

What it asks, over the window (designfigures.window): at every read, each figure the original drew that now stands on its screen dot
for dot (STILL of its body) has an entry among those of the read before (with "kept": among the figures kept). A figure that is partly
covered, or that "draws" or "figures" do not describe, is not asked about; nor is one whose lit dots (STILL of them) are lit dots of figures drawn
after it, or in the shown pass, that have an entry (an old strip under a wider new one; old shots inside what the pass drew). A kind without an entry in no more than 1 of RARE figures is named, not failed. "in_play" as elsewhere.
"""
import collections
import types

import numpy as np

from . import designfigures as fig, designsim as sim
from .designfile import expression, num

RARE = 1000                               # a kind may be without an entry once in so many of its figures: named, no fault
STILL, OLD = 0.98, 50                     # part of the body that must be on the screen; reads without it after which a place is forgotten
KEYS = ('at', 'first', 'size', 'count', 'x', 'y')


class Reader:
    """The list as the design says to read it."""

    def __init__(self, q):
        lack = [k for k in KEYS if k not in q]
        if lack:
            raise ValueError('"list" lacks %s' % ', '.join(lack))
        self.at, self.first, self.size, self.near = num(q['at']), num(q['first']), num(q['size']), int(q.get('near', 8))
        self.count, self.x, self.y = (expression(q[k]) for k in ('count', 'x', 'y'))
        self.when = expression(q.get('when', 1))
        k = q.get('kept')
        self.kept = None if k is None else [expression(k.get(n, v)) for n, v in
                                            (('x', q['x']), ('y', q['y']), ('width', 16), ('lines', 16), ('when', 1))]

    def read(self, m):
        """-> [((x, y) of its figure or None, the rectangle it writes or None)]"""
        was, out = m.reg('ix'), []
        for i in range(self.count(m)):
            m.reg('ix', (self.first + self.size * i) & 0xFFFF)
            at = (self.x(m), self.y(m)) if self.when(m) else None
            box = None
            if self.kept and self.kept[4](m):
                box = tuple(f(m) for f in self.kept[:4])
            out.append((at, box))
        m.reg('ix', was)
        return out


def half_inside(held, box):
    """A held figure (its top left, and the size its own entry wrote) half or more inside the rectangle"""
    x, y, w, h = box
    a = max(0, min(held[0] + held[2], x + w) - max(held[0], x))
    b = max(0, min(held[1] + held[3], y + h) - max(held[1], y))
    return 2 * a * b >= held[2] * held[3]


class Draws:
    """No "list": the figures drawn since the last read are the entries; the read is where the picture is shown."""
    kept, near = None, 0

    def __init__(self, at):
        self.at = at


class Entries:
    """What the design has after a read: the entries of that read, or with "kept" all the figures it still holds."""

    def __init__(self, reader, drop):
        self.q, self.drop, self.have = reader, drop, None
        self.held = []                                   # [(x, y, width, lines)] with "kept"
        self.missed = 0

    def take(self, rows):
        if self.drop:                                    # the planted fault: the first figure entry of every read is lost
            k = next((i for i, (at, _) in enumerate(rows) if at), None)
            if k is not None:
                rows = rows[:k] + [(None, rows[k][1])] + rows[k + 1:]
        if self.q.kept:
            for _, box in rows:
                if box:
                    self.held = [p for p in self.held if not half_inside(p, box)]
            self.held += [(at[0], at[1], box[2] if box else 16, box[3] if box else 16) for at, box in rows if at]
            self.have = [p[:2] for p in self.held]
        else:
            self.have = [at for at, _ in rows if at]

    def covers(self, f):
        n = self.q.near
        return any(abs(x - f.x) <= n and abs(y - f.y) <= n for x, y in self.have)


def left_over(f, born, stand, drawn):
    """A figure without an entry whose lit dots are lit dots of figures that have one: those standing that were drawn after it, and,
    for an old one, those the shown pass drew (`drawn`)"""
    lit = np.zeros((192, 256), bool)
    for g, later, has in stand:
        if has and later > born:
            lit[g.at] |= g.lit
    for g in drawn:
        lit[g.at] |= g.lit
    return lit[f.at][f.lit].mean() >= STILL


def run(d, plant):
    q = d.conf.data.get('list')
    shown = d.conf.window.shown if d.conf.window else {num(d.conf.data['loop'])} if 'loop' in d.conf.data else set()
    if not q and not (d.conf.draw_at and shown):
        return d.say(None, 'list', 'the design has no "list", and no "draws" with a "proof" or "loop" to take the draws as the list')
    if not d.recs:
        return d.say(None, 'list', 'no recording')
    reader = Reader(q) if q else Draws(min(shown))
    last, words = fig.window(d)
    in_play = getattr(d.conf, 'in_play', None)
    total = reads = under = 0
    of = collections.Counter()                           # kind -> its figures asked about
    seen = {}                                            # kind -> [times, where first, screen]
    planted_miss = 0
    at = {reader.at} if q else shown
    stops = sorted(set(d.conf.draw_at) | at)
    for r in d.recs:
        real, broken = Entries(reader, False), Entries(reader, True) if plant else None
        live, new = {}, {}                               # (x, y, picture) -> [Figure, read it was last seen at, read it was drawn before]

        def hit(n, m):
            nonlocal total, reads, planted_miss, under
            if m.reg('pc') in d.conf.draw_at:
                new.update(fig.drawn(d, m))
            if m.reg('pc') not in at:
                return
            for k, f in new.items():
                live[k] = [f, reads, reads]
            rows = reader.read(m) if q else [((f.x, f.y), None) for f in new.values()]
            new.clear()
            if not q:                                    # the draws of this picture, against this picture
                real.take(rows)
                if broken:
                    broken.take(rows)
            if real.have is not None and live and (not in_play or in_play(m)):
                scr, stand = fig.Screen(m), []
                for k, v in list(live.items()):
                    f = v[0]
                    part, dots = scr.match(f)
                    if part < STILL or not fig.shows(f, dots):
                        if reads - v[1] > OLD:
                            del live[k]
                        continue
                    v[1] = reads
                    stand.append((f, v[2], real.covers(f)))
                now = [g for g, _, born in live.values() if born == reads and real.covers(g)]     # drawn in the shown pass, and held
                for f, born, known in stand:
                    if not known and left_over(f, born, stand, now if born < reads else ()):      # drawn: matching dot for dot or not
                        under += 1
                        continue
                    total += 1
                    of[f.kind] += 1
                    if broken and broken.have is not None and not broken.covers(f):
                        planted_miss += 1
                    if not known:
                        e = seen.setdefault(f.kind, [0, 'recording %d frame %d at x %d y %d, %d entries' % (
                            d.recs.index(r) + 1, n, f.x, f.y, len(real.have)), fig.picture(d, m, f)])
                        e[0] += 1
            reads += 1
            if q:
                real.take(rows)
                if broken:
                    broken.take(rows)
        _, _, e = sim.walk(r, stops, hit, last=last)
        if e:
            return d.say(None, 'list', 'the replay broke off: %s' % e)
    missed = sum(v[0] for v in seen.values())
    if not total:
        return d.say(None, 'list', 'no drawn figure ever stood on the screen when the list was read (%d reads, %s): look at "at", "draws" '
                                   'and "figures"' % (reads, words))
    if plant:
        ok = planted_miss > missed
        return d.say(ok, 'list', 'planted fault %s: one entry lost at every read -> %d figures without an entry, from %d' % (
            'CAUGHT' if ok else 'MISSED', planted_miss, missed))
    for k, v in seen.items():
        d.detail('list', k, v[0], v[1])
    how = ('kept from the list' if reader.kept else 'in the read before') if q else 'drawn in the pass it stands in (no "list": the draws are it)'
    words += ', %d older pictures under newer ones left out' % under if under else ''
    if missed and not q:
        d.sheet([v[2] for v in seen.values()][:12], 4, 'list.png', list(seen)[:12])
        return d.say(None, 'list', '%d of %d figures standing on the screen were not drawn in that pass (%d reads, %s): %s -> list.png. Say in "list" '
                                   'where the game holds them (with "kept" if the sprite stays up)' % (
                                       missed, total, reads, words, '; '.join('%s %d times, first %s' % (k, v[0], v[1]) for k, v in list(seen.items())[:4])))
    if missed:
        rare = all(v[0] * RARE <= of[k] for k, v in seen.items())
        d.sheet([v[2] for v in seen.values()][:12], 4, 'list.png', list(seen)[:12])
        return d.say(rare, 'list', '%d of %d figures standing on the original\'s screen have no entry %s (%d reads, %s)%s: %s -> list.png' % (
            missed, total, how, reads, words, ', no more than 1 in %d of a kind: look at them' % RARE if rare else '', '; '.join('%s %d times, first %s' % (k, v[0], v[1]) for k, v in list(seen.items())[:4])))
    return d.say(True, 'list', '%d figures standing on the original\'s screen, each with an entry %s (%d reads, %s)' % (total, how, reads, words))


# --- the part of designcheck's self-check ------------------------------------------------------------------------------------------------
def selfcheck():
    """-> failures. An old shot inside what the shown pass drew is no figure without an entry; one with a dot outside is."""
    def one(x, w):
        return types.SimpleNamespace(at=(slice(10, 12), slice(x, x + w)), lit=np.ones((2, w), bool))
    old, drawn, bad = one(20, 4), [one(16, 6), one(22, 6)], []
    for what, f, by, want in (('inside two figures the pass drew', old, drawn, True), ('inside one alone', old, drawn[:1], False), ('nothing drawn', old, [], False)):
        if bool(left_over(f, 3, [], by)) is not want:
            bad.append('designcheck: list, %s: left over %s' % (what, not want))
    return bad
