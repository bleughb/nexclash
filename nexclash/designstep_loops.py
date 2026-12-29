"""Design check step "loops": every loop of the ORIGINAL that waits for the frame by a HALT of its own and draws is known to the design:
a fade, a message, a map, a melting screen. The design's times are worked out for the main loop; a hook that is quick enough there can
make such a scene slower than the original, and the pace test of the build measures one loop only.

Found in the replay: at each HALT an interrupt ends, which hooks and draws ran since the HALT before it. A loop is named by its HALT, or
by the CALL when the HALT stands in a small routine of its own. The main loop is the one that passes "loop"; without "loop", the only
one there is. Its further HALTs in the same pass count with it. A HALT that drew only ONCE is a wait, not a loop (in loops.txt).

The optional design.json field "loops": {"0x9000": "how its pace is kept, or why it cannot suffer"}. Undeclared: CANNOT SAY without the
field, FAULT with it. After the build each of them gets its `- Pace loop:` line (python -m nexclash.looppace measures it).
NOT seen: a loop that waits without HALT (it reads a counter or a port), and one the recording never reached.
"""
from .designfile import num

WORDS = 3                                                # words a reason has at least


def found(covers, loop=None):
    """[Cov] -> ({loop's own address: [passes that drew, frames a pass, first frame, what it reached]}, those of the main loop's pass)"""
    rows, after, main = {}, {}, set()
    for c in covers:
        for a, sets in c.waits.items():
            for what, (times, frames, first) in sets.items():
                if loop in what:
                    main.add(a)
                if what - {loop}:
                    e = rows.setdefault(a, [0, 0, first, set()])
                    e[0] += times
                    e[1] += frames
                    e[2] = min(e[2], first)
                    e[3] |= what - {loop}
        for a, v in c.after.items():
            after.setdefault(a, set()).update(v)
    if loop is None and len(rows) == 1:
        main = set(rows)
    more = True
    while more:                                          # a further HALT of the main pass: always comes after one of them, never after itself
        more = {a for a, v in after.items() if a not in main and v <= main}
        main |= more
    return rows, main


def lacking(rows, main, said):
    return [a for a in sorted(rows) if a not in main and rows[a][0] > 1 and len(str(said.get(a, '')).split()) < WORDS]


def run(d, plant):
    if not d.recs:
        return d.say(None, 'loops', 'no recording')
    field = d.conf.data.get('loops')
    said = {num(a): v for a, v in (field or {}).items()}
    loop = num(d.conf.data['loop']) if 'loop' in d.conf.data else None
    covers = [d.cover(r) for r in d.recs]
    cut = [e for *_, e in covers if e]
    if cut:
        return d.say(None, 'loops', 'the replay broke off: %s' % cut[0])
    rows, main = found([c for c, *_ in covers], loop)
    if plant:
        if not rows:
            return d.say(None, 'loops', 'no loop waits by HALT and draws: nothing to plant with')
        a = max(rows, key=lambda a: rows[a][0])
        got = a in lacking({**rows, a: [2] + rows[a][1:]}, main - {a}, {k: v for k, v in said.items() if k != a})
        return d.say(got, 'loops', 'planted fault %s: the loop %s taken off the design -> %s' % (
            'CAUGHT' if got else 'MISSED', d.hx(a), 'reported' if got else 'not reported'))

    def line(a):
        n, frames, first, what = rows[a]
        return '%s: %d passes of %.1f frames, first at frame %d, reaches %s' % (
            d.hx(a), n, frames / n, first, ' '.join(d.hx(x) for x in sorted(what)[:4]) + (' ..' if len(what) > 4 else ''))
    bad = lacking(rows, main, said)
    for a in sorted(rows):
        d.detail('loops', line(a), 'main loop' if a in main else 'NOT DECLARED' if a in bad else said.get(a, 'once: a wait'))
    for a in sorted(set(said) - set(rows)):
        d.detail('loops', d.hx(a), 'declared, never seen to wait and draw')
    if bad:
        return d.say(None if field is None else False, 'loops', '%d loops with a HALT of their own draw and are not in "loops": %s' % (
            len(bad), '; '.join(map(line, bad[:6]))))
    if not rows:
        return d.say(True, 'loops', 'no loop waits by HALT and draws; a wait of another kind is not seen')
    own = [a for a in sorted(rows) if a not in main and rows[a][0] > 1]
    return d.say(True, 'loops', 'the main loop waits at %s; %s' % (
        ' '.join(d.hx(a) for a in sorted(main & set(rows))) or 'no HALT',
        '%d more, all declared: %s' % (len(own), ' '.join(map(d.hx, own))) if own else 'no other loop with a HALT draws'))
