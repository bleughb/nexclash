"""Design check step "writers": every place of the ORIGINAL that draws something that moves is known to the design. A kind the design left
out (a countdown over a head, a shot, a second drawer) is no picture "neighbours" can find and no wrong dot "proof" counts when it is
drawn after the moment the proof looks at.

At the end of each frame in play ("in_play"; without it every frame) the bytes of the screen and of the figures' buffer that changed are
put to the instruction that wrote them last. An instruction that did so at MANY different bytes draws something that moves, scrolls or is
printed. Each has to be named: in "writers" {"0x9000-0x9040": "the figure drawer", "0x9A10": "the countdown: stays the game's"}, or in "hidden",
"changes" or "readers", or by its address in "hooks" and "draws". Without "writers": CANNOT SAY; with it an unnamed one is a FAULT.

One routine may serve several kinds. So the code of the start state is searched too: a CALL or JP to the entry of such a routine that NO recording ran
may draw a kind nobody has seen (a countdown the player never set off). It is named by its own address in the same way.

Not seen: what is drawn and gone inside one frame, a computed call, and a kind with a drawer of its own that no recording ran.
"""
import numpy as np

from . import designsim as sim
from .designfile import holding, num

MANY, TIMES, NEAR = 24, 3, 16                            # bytes written, frames; instructions this close are one routine
WORDS = 2
LENGTH = 256                                             # bytes from a routine's entry to the instruction that writes


class Watch:
    """rows: {instruction: [bytes it wrote (a set), frames, first frame]}"""

    def __init__(self, conf):
        self.conf, self.rows, self.at, self.was = conf, {}, None, None

    def tell(self, n, m, cov):
        if self.at is None:
            self.at = np.nonzero(np.frombuffer(holding(self.conf, m), np.uint8))[0]
            self.was = m.mem[self.at].copy()
            return
        now = m.mem[self.at]
        new = self.at[now != self.was]
        self.was = now.copy()
        in_play = getattr(self.conf, 'in_play', None)
        if in_play and not in_play(m):
            return
        by = {}
        for p in new.tolist():
            by.setdefault(cov.wpc[p], []).append(p)
        for pc, ps in by.items():
            e = self.rows.setdefault(int(pc), [set(), 0, n])
            e[0].update(ps)
            e[1] += 1


def named(data):
    """-> [(first, last)] of every address the design explains"""
    out = []
    for field in ('writers', 'hidden', 'changes', 'readers'):
        for k, v in (data.get(field) or {}).items():
            if k in ('ink', 'kept') or len(str(v).split()) < WORDS:
                continue
            a = [num(x) for x in str(k).split('-')]
            out.append((int(a[0]), int(a[-1])))
    return out


def unknown(rows, spans):
    """-> [[instructions of one routine]] nobody named, the busiest first"""
    left = sorted(a for a, (where, n, _) in rows.items() if len(where) >= MANY and n >= TIMES and a and not any(lo <= a <= hi for lo, hi in spans))
    out = []
    for a in left:
        if out and a - out[-1][-1] <= NEAR:
            out[-1].append(a)
        else:
            out.append([a])
    return sorted(out, key=lambda q: -max(rows[a][1] for a in q))


def entries(mem, ran, writers, spans=()):
    """The entries of the routines the writers stand in (a range the design names with a writer in it is one such routine), from the CALLs that ran, and the jumps in front of them -> {entry}"""
    def word(p):
        return int(mem[p + 1]) | int(mem[p + 2]) << 8

    def at(a):
        return {1: 5, 2: 2, 3: 0}.get(a >> 14, 8) * 0x4000 + (a & 0x3FFF)
    first = {}                                           # entry -> where the jumps behind it lead
    for p in np.nonzero(ran[:0x20000 - 2] & (np.isin(mem[:0x20000 - 2], (0xCD, 0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC))))[0].tolist():
        t = word(p)
        if ran[p + 1] and ran[p + 2] and t >= 0x4000 and ran[at(t)]:
            way = [t]
            while len(way) < 4 and mem[at(way[-1])] == 0xC3:
                way.append(word(at(way[-1])))
            first[t] = way
    whole = [(lo, hi) for lo, hi in spans if any(lo <= a <= hi for a in writers)]
    return {x for w in first.values() if any(0 <= a - w[-1] < LENGTH for a in writers) or any(lo <= w[-1] <= hi for lo, hi in whole) for x in w}


def never_run(mem, ran, targets):
    """-> [(address, target)] of the CALLs and JPs to a target in RAM that did not run"""
    hit = np.isin(mem[:0x20000 - 2], (0xCD, 0xC3, 0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC)) & ~ran[:0x20000 - 2] & np.isin(
        mem[1:0x20000 - 1].astype(int) | mem[2:0x20000].astype(int) << 8, sorted(targets))
    return [(sim.cpu(p), int(mem[p + 1]) | int(mem[p + 2]) << 8) for p in np.nonzero(hit)[0].tolist()]


def run(d, plant):
    if not d.recs:
        return d.say(None, 'writers', 'no recording')
    data, rows, ran = d.conf.data, {}, 0
    for r in d.recs:
        c, _, _, e = d.cover(r)
        ran = ran | (c.ex > 0)
        if e:
            return d.say(None, 'writers', 'the replay broke off: %s' % e)
        for a, (where, n, first) in d.writers[r].rows.items():
            q = rows.setdefault(a, [set(), 0, first])
            q[0] |= where
            q[1] += n
    spans = named(data)
    if plant:
        every = unknown(rows, [])
        if not every:
            return d.say(None, 'writers', 'nothing on the screen moves in play: nothing to plant with')
        one = every[0]
        rest = [(a, a) for q in every[1:] for a in q]
        got = unknown(rows, rest) == [one]
        return d.say(got, 'writers', 'planted fault %s: every routine named but the one at %s -> %s' % (
            'CAUGHT' if got else 'MISSED', d.hx(one[0]), 'reported' if got else 'not reported'))
    for a, (where, n, first) in sorted(rows.items()):
        d.detail('writers', d.hx(a), '%d bytes, %d frames, first at %d' % (len(where), n, first), 'named' if any(lo <= a <= hi for lo, hi in spans) else '')
    left = unknown(rows, spans)
    moving = [a for a, (where, n, _) in rows.items() if len(where) >= MANY and n >= TIMES]
    mem = sim.openstart(d.recs[0]).mem
    calls = [(a, t) for a, t in never_run(mem, ran, entries(mem, ran, moving, spans)) if not any(lo <= a <= hi for lo, hi in spans)] if moving else []
    for a, t in calls:
        d.detail('writers', 'never run:', d.hx(a), '->', d.hx(t))
    if calls and not left:
        return d.say(False if 'writers' in data else None, 'writers', '%d places call a drawer of moving things and no recording ran them: a kind nobody has seen? %s' % (
            len(calls), ', '.join('%s -> %s' % (d.hx(a), d.hx(t)) for a, t in calls[:10])))
    if left:
        text = '%d routines draw something that moves in play and are not in the design (what is it: a kind left out, scenery, text?): %s' % (len(left), '; '.join(
            '%s%s (%d bytes, %d frames, first at %d)' % (d.hx(q[0]), '-' + d.hx(q[-1]) if len(q) > 1 else '', len(set().union(*(rows[a][0] for a in q))), max(rows[a][1] for a in q),
                                                        min(rows[a][2] for a in q)) for q in left[:8]))
        text += '. Calls of a drawer no recording ran: ' + ', '.join('%s -> %s' % (d.hx(a), d.hx(t)) for a, t in calls[:10]) if calls else ''
        return d.say(False if 'writers' in data else None, 'writers', text)
    return d.say(True, 'writers', 'every routine that draws something that moves in play is named (%d instructions)' % sum(len(w) >= MANY for w, *_ in rows.values()))
