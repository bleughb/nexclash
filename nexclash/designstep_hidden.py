"""Design check step "hidden": every program place of the ORIGINAL that takes a shown figure off the screen (the game's own erase, a new
room painted row by row, a text window, a cleared screen), or gives it ink of the paper's colour, is in the design. Sprites stay where
the screen's dots go unless a hook takes them off.

The optional design.json field "hidden" (without it: CANNOT SAY): {"0x9000": "what the design does there", "0x9100-0x91FF": "..",
"ink": ".."}. A place is the instruction that wrote the screen bytes; "ink" is ink equal to paper over dots that are still set.

A figure counts as shown when SHOWN of its body is on the screen at the end of a frame, and as gone when under a fifth of the dots it
showed are still set and seen. Not counted: a figure that is drawn again as the same kind within MOVED dots (it moved; a hiding in the
very frames of a move goes unseen). Only the window is covered (designfigures.window): an ending the recording never reached is not.
"""
import collections

from . import designfigures as fig, designsim as sim
from .designfile import num

SHOWN, GONE, MOVED, WAIT = 0.85, 0.2, 16, 200           # WAIT: frames a drawn figure may take to reach the screen
SHARE = 0.25                                            # a place that wrote this part of the lost bytes is a cause


def declared(data):
    """-> [(first, last) or "ink"]"""
    out = []
    for k in data:
        if k == 'ink':
            out.append(k)
        else:
            a = [num(x) for x in str(k).split('-')]
            out.append((a[0], a[-1]))
    return out


def undeclared(causes, places):
    return [c for c in causes if not (c in places if c == 'ink' else any(p != 'ink' and p[0] <= c <= p[1] for p in places))]


def scan(d, rec, last, causes):
    """One recording -> (figures shown, why the replay broke off or None); causes: {address or "ink": [times, where first, screen]}"""
    cov = sim.Cov()
    live, new, total = {}, {}, [0]                       # (x, y, picture) -> [Figure, frame last drawn, dots shown or None]

    def hit(n, m):
        for k, f in fig.drawn(d, m):
            new[k] = f

    def each(n, m):
        for k, f in new.items():
            if k in live:
                live[k][1] = n
            else:
                live[k] = [f, n, None]
        fresh = dict(new)
        new.clear()
        if not live:
            return
        scr = fig.Screen(m)
        for k, v in list(live.items()):
            f, when, was = v
            part, dots = scr.match(f)
            if was is None or k in fresh:
                if part >= SHOWN and fig.shows(f, dots):
                    total[0] += was is None
                    v[2] = dots
                    continue
                if was is None:
                    if n - when > WAIT:
                        del live[k]
                    continue
            count = int(was.sum())
            if int((was & dots).sum()) >= GONE * count:
                continue
            del live[k]
            if int((was & scr.bits[f.at]).sum()) >= 0.8 * count:
                found = ['ink']
            elif any(k2 != k and t >= when and g.kind == f.kind and abs(g.x - f.x) <= MOVED and abs(g.y - f.y) <= MOVED
                     for k2, (g, t, _) in list(live.items())):
                continue                                 # drawn again close by: it moved
            else:
                found = writers(cov, m, f, was & ~scr.bits[f.at])
            for c in found:
                e = causes.setdefault(c, [0, '%s frame %d at x %d y %d' % (f.kind, n, f.x, f.y), fig.picture(d, m, f)])
                e[0] += 1
    _, _, e = sim.walk(rec, sorted(d.conf.draw_at), hit, c=cov, each=each, last=last)
    return total[0], e


def writers(cov, m, f, lost):
    """The places that last wrote the screen bytes under the lost dots"""
    from .designfile import SCREEN_ROW
    ys, xs = lost.nonzero()
    bank = 7 if m.out7ffd & 8 else 5
    at = {bank * 0x4000 + int(SCREEN_ROW[f.at[0].start + y]) + (f.at[1].start + x) // 8 for y, x in zip(ys, xs)}
    n = collections.Counter(int(cov.wpc[a]) for a in at)
    n.pop(0, None)
    return [c for c, k in n.most_common() if k >= SHARE * len(at)] or [c for c, _ in n.most_common(1)]


def run(d, plant):
    data = d.conf.data.get('hidden')
    if data is None:
        return d.say(None, 'hidden', 'the design has no "hidden" (the program places that take a shown figure off the screen)')
    if not d.recs:
        return d.say(None, 'hidden', 'no recording')
    places = declared(data)
    last, words = fig.window(d)
    causes, shown = {}, 0
    for r in d.recs:
        n, e = scan(d, r, last, causes)
        shown += n
        if e:
            return d.say(None, 'hidden', 'the replay broke off: %s' % e)
    if not shown:
        return d.say(None, 'hidden', 'no drawn figure was ever seen on the screen (%s): look at "draws" and "figures"' % words)

    def name(c):
        return c if c == 'ink' else '0x%04X' % c
    order = sorted(causes, key=lambda c: -causes[c][0])
    bad = undeclared(order, places)
    if plant:
        if not causes:
            return d.say(None, 'hidden', 'no figure was taken off (%s): nothing to plant with' % words)
        rest = [(c, c) if c != 'ink' else c for c in order[1:]]
        ok = order[0] in undeclared(order, rest)
        return d.say(ok, 'hidden', 'planted fault %s: every place declared but %s -> %s' % (
            'CAUGHT' if ok else 'MISSED', name(order[0]), 'reported' if ok else 'not reported'))
    d.sheet([causes[c][2] for c in order][:24], 4, 'hidden.png', ['%s x%d' % (name(c), causes[c][0]) for c in order][:24])
    for c in order:
        d.detail('hidden', name(c), causes[c][0], causes[c][1], '' if c not in bad else 'NOT DECLARED')
    if bad:
        return d.say(False, 'hidden', '%d of %d places that take a figure off are not in "hidden" (%s): %s -> hidden.png' % (
            len(bad), len(order), words, '; '.join('%s x%d (%s)' % (name(c), causes[c][0], causes[c][1]) for c in bad[:6])))
    return d.say(True, 'hidden', '%d figures shown; every place that took one off is declared (%s) over %s; what the recording never '
                                 'reaches is not covered' % (shown, ', '.join(name(c) for c in order) or 'none did', words))
