"""Design check step "compared": what the design's proof compares with the original, said plainly. A proof that asks only where a figure stands and
how it is turned passes a design that shows the wrong picture there.

The shared proof (no "model" with a `check` of its own) compares the picture on the screen dot for dot: place, mirror, picture and dots of every
figure; the colours are for the steps kinds and colour. A model's own `check` says it: COMPARES = ('place', 'mirror', 'picture', 'dots') in the model
file. Without that line: CANNOT SAY; without picture or dots: FAULT. It is the model's word: that the check does so is shown by the step faults.
"""
ALL = ('place', 'mirror', 'picture', 'dots', 'colour')


def judge(own, said):
    """own: the model has a check of its own; said: its COMPARES or None -> (True / False / None, words)"""
    what = said if said is not None else None if own else ALL[:4]
    if what is None:
        return None, "the model's own check does not say what it compares: COMPARES = (..) of %s" % ', '.join(ALL)
    what = (what,) if isinstance(what, str) else tuple(what)
    if set(what) - set(ALL):
        return None, 'COMPARES knows %s, not %s' % (', '.join(ALL), ', '.join(sorted(set(what) - set(ALL))))
    lost = [q for q in ALL if q not in what]
    return not {'picture', 'dots'} & set(lost), 'the proof compares %s; it does NOT compare %s' % (', '.join(what) or 'nothing', ', '.join(lost) or '(nothing left out)')


def run(d, plant):
    if plant:
        got = judge(True, ('place', 'mirror'))[0] is False
        return d.say(got, 'compared', 'planted fault %s: a proof of places and mirrors alone' % ('CAUGHT' if got else 'MISSED'))
    ok, words = judge('check' in vars(d.conf), getattr(d.conf, 'COMPARES', None))
    d.say(ok, 'compared', words)
