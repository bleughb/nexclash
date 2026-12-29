"""Design check step "ready": no picture of a figure is worked out while play runs.

Owner, 2026-12-28 ("Add the rule"): ready-made pictures are the standard: ready BEFORE PLAY, only uploaded in play. Since 2026-12-29 they
are made at start-up, once, from the game's own banks in memory (nexclash/startpics.py: the engine gives a recipe, the PC proves it gives
its pictures byte for byte); neither a .nex nor a patch carries them. What a build still carries: python -m nexclash.derived.
Working a figure out from the game's bytes in play (decode, shift, widen, fill, outline, colour) costs time in busy scenes and leaves
nothing listed to paint. What the released engines need besides (60 of them read, 2026-12-28) is allowed:
- cutting or stacking ready pictures in play for depth, text or an overlap of the original: counts as ready-made;
- "before_play": pictures made by code of the game's own engine at the start or at a level load, never in play;
- "run_time": figures whose pictures cannot be listed, or are too many: for all of them, or for the kinds named.
A colour read from the screen is no reason: a figure has one fixed colour of its own.

The design.json field "ready": true, or {"before_play": "what is made, and when"} and/or {"run_time": "why" or {"KIND": "why"}}.
Undeclared or without a real reason: FAULT. The answer names the room the listed pictures take (16 colours, 1 dot of margin). NOT proved
here: that the list is complete - the steps proof and neighbours look for a picture it lacks, and the build's own count of figures
without their picture (nexclash/spritecheck.py) must be 0 over the whole recording. No released game is asked.
"""
WORDS = 6                                                # words a reason has at least


def room(figures):
    """-> (pictures, bytes of 16 x 16 patterns of 16 colours with 1 dot of margin all round)"""
    n = size = 0
    for f in figures:
        n += len(f.at)
        size += len(f.at) * 128 * ((f.w * 8 + 17) // 16) * ((f.h + 17) // 16)
    return n, size


def reasons(q):
    """[(what, its reason)] of an answer that is not true"""
    out = [('before play', q['before_play'])] if 'before_play' in q else []
    r = q.get('run_time')
    return out + ([(k, v) for k, v in r.items()] if isinstance(r, dict) else [('in play', r)] if 'run_time' in q else [])


def problem(data):
    """What the field lacks, or None"""
    q = data.get('ready')
    if q is True:
        return None
    if not isinstance(q, dict) or not q or set(q) - {'before_play', 'run_time'} or not reasons(q):
        return ('"ready" is not answered: true (every picture is ready before play, made at start-up by a recipe), {"before_play": "what is made, and '
                'when"} or {"run_time": "why the pictures cannot be listed", or {"KIND": "why"}}')
    kinds = {f.get('kind') for f in data.get('figures', []) if isinstance(f, dict)}
    if isinstance(q.get('run_time'), dict) and set(q['run_time']) - kinds:
        return '"ready": run_time names %s, the kind of no figure' % ', '.join(sorted(set(q['run_time']) - kinds))
    short = [k for k, v in reasons(q) if not isinstance(v, str) or len(v.split()) < WORDS]
    return '"ready": the reason for %s has under %d words' % (', '.join(short), WORDS) if short else None


def run(d, plant):
    data = d.conf.data
    if plant:
        got = problem({k: v for k, v in data.items() if k != 'ready'}) and problem({'ready': {'run_time': 'it is easier'}})
        return d.say(bool(got), 'ready', 'planted fault %s: the answer taken away, and a reason that says nothing' % ('CAUGHT' if got else 'MISSED'))
    why = problem(data)
    if why:
        return d.say(False, 'ready', why)
    n, size = room(d.conf.figures)
    if data['ready'] is True:
        return d.say(True, 'ready', '%d pictures ready before play, %d KB of memory' % (n, -(-size // 1024)))
    d.say(True, 'ready', 'pictures not made at start-up: ' + '; '.join('%s: %s' % q for q in reasons(data['ready'])))
