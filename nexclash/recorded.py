"""The player's own keys, read back from a recording. GPL-3.0-or-later.

One replay gives, per frame, the keys the game read, and at every run of the pass address the screen (and the `Pace state`
bytes). From that: the start keys, the keys used in play (inputs()) and the player's route keyed to the pass count
(route()), so the original and a build get the same key at the same pass. Nothing is guessed: a press that only a read of
several half-rows at once showed names no key, and then the recording gives no start keys (the reason is returned).

Play starts at the first pass from which the pass address keeps running (no gap over GAP frames for REGULAR frames); the
keys before it are the start keys. A game whose title runs the pass too is taken as play from the title: the dry run and the
reach check stay the judges, and the notes' `Pace start` line always wins.
"""
import collections

GAP = 25            # frames: passes further apart than this are not yet play (a title, a loading wait)
REGULAR = 150       # ... for this many frames without such a gap
EPISODE = 8         # frames: an any-key read this close to a named key is that same press
SHARE = 0.05        # a key held in less than this share of the keyed play frames is no play key (pause, quit)
MOST = 5            # play keys given at most
FRAMES = 15000      # frames of the recording replayed at most (5 minutes)
SAMPLE = range(0x4000, 0x5B00, 13)      # screen addresses kept at every pass
CHECKED = 64        # ... of them, those that change rarely are compared (signature(), parted())
BUSY_WINDOW = 20    # updates
UPDATES_MOST = 1500  # the longest route the speed test plays
START_HELD = 5       # frames a start key is held at least (pacerun.start_keys' own hold)
OPENING = 250       # frames of play whose presses belong to the recording's opening (inputs()['opening'])
VERSION = 5          # raise it when inputs() reads differently: a kept reading is made again


def read(path, at, state=(), frames=FRAMES, replay=None):
    """One replay of the recording `path` -> dict(keys={frame: {key}}, unnamed=[frames], passes=[frame], state=[tuple],
    screen=[bytes], between=[{key}], frames=n,
    error). between[i]: the keys read since the pass before, up to pass i, in the order the program ran (a frame number
    cannot say whether a read came before or after a pass of the same frame). at: the pass address. replay: tests pass a fake (path, at, stop, on_read, on_pass)."""
    from . import rzx
    keys, many, passes, states, screens = {}, {}, [], [], []
    since, between = [set(), set()], []             # keyboard and Kempston keys read since the last pass
    kempston = {'bad': False, 'frames': collections.defaultdict(set)}

    def on_read(frame, port, value):
        got = rzx.keys_of_read(port, value)
        if port & 0xFF == 0x1F:                 # no joystick there reads as noise: then none of its bits is a key
            if value != 0xFF and (value & 0xE0 or value & 3 == 3 or value & 12 == 12):
                kempston['bad'] = True
            kempston['frames'][frame].update(got)
            since[1].update(got)
        elif got:
            keys.setdefault(frame, set()).update(got)
            since[0].update(got)
        elif not port & 1 and port >> 8 not in rzx.ROW_KEYS and value & 0x1F != 0x1F:
            many[frame] = True

    def on_pass(frame, mem):
        passes.append(frame)
        states.append(tuple(mem[a] for a in state))
        screens.append(bytes(mem[a] for a in SAMPLE))
        between.append((since[0].copy(), since[1].copy()))
        for s in since:
            s.clear()

    n, error = (replay or _replay)(path, at, frames, on_read, on_pass)
    if not kempston['bad']:
        for f, got in kempston['frames'].items():
            if got:
                keys.setdefault(f, set()).update(got)
    named = sorted(keys)
    between = [k if kempston['bad'] else k | j for k, j in between]
    return dict(keys=keys, unnamed=_unnamed(sorted(many), named), passes=passes, state=states, screen=screens,
                between=between, frames=n, error=error)


def _replay(path, at, stop, on_read, on_pass):
    import skoolkit.rzxplay as rp
    from . import rzx
    old = rp.RZXTracer.read_port

    def read_port(self, registers, port):
        value = old(self, registers, port)
        on_read(self.context.frame_count, port, value)
        return value
    rp.RZXTracer.read_port = read_port
    try:
        return rzx.trace(path, {at}, lambda pc, sim: on_pass(sim.tracer.context.frame_count, sim.memory), stop=stop)
    finally:
        rp.RZXTracer.read_port = old


def _unnamed(many, named):
    """The first frame of each any-key press (a run of frames) with no named key within EPISODE frames of it."""
    out, runs = [], []
    for f in many:
        if runs and f - runs[-1][1] <= 2:
            runs[-1][1] = f
        else:
            runs.append([f, f])
    for a, b in runs:
        if not any(a - EPISODE <= f <= b + EPISODE for f in named):
            out.append(a)
    return out


def play_start(passes):
    """The frame play starts at (module docstring), None when the pass never runs regularly."""
    first = 0
    for i in range(1, len(passes) + 1):
        if i == len(passes) or passes[i] - passes[i - 1] > GAP:
            if passes[i - 1] - passes[first] >= REGULAR:
                return passes[first]
            first = i
    return None


def inputs(got):
    """read()'s result -> dict(play, start (schedule text or None), start_why, keys (list or None), keys_why)."""
    from .rzx import key_schedule
    play = play_start(got['passes'])
    if play is None:
        why = 'the pass address never runs regularly in the recording'
        if got['error']:
            why += ' (%s)' % got['error'][:80]
        return dict(play=None, start=None, start_why=why, keys=None, keys_why=why)
    early = [f for f in got['unnamed'] if f < play]
    before = sorted((f, k) for f, k in got['keys'].items() if f < play)
    start, start_why = None, None
    if early:
        start_why = ('a key pressed at frame %d, before play, was read from several half-rows at once: it names no key'
                     % early[0])
    elif not before:
        start_why = 'no key pressed before play (frame %d)' % play
    else:
        start = held_long(key_schedule(before))
    # the presses from the first start key into play, moved to frame 30: what to press when the start keys alone leave a run
    # that dies or waits (Camelot Warriors: SPACE, a sword stroke 95 frames later, then Q)
    opened = None
    if start:
        early_on = sorted((f, k) for f, k in got['keys'].items() if f <= play + OPENING)
        shift = early_on[0][0] - 30
        opened = held_long(key_schedule([(f - shift, k) for f, k in early_on]))
    used = collections.Counter(k for f, ks in got['keys'].items() if f >= play for k in ks)
    keyed = sum(1 for f in got['keys'] if f >= play)
    keys = [k for k, n in sorted(used.items(), key=lambda kv: (-kv[1], kv[0])) if n >= SHARE * keyed][:MOST]
    return dict(play=play, start=start, start_why=start_why, opening=opened, keys=keys or None,
                keys_why=None if keys else 'no named key in play')


def held_long(schedule):
    """The schedule with every press at least START_HELD frames long, ending 2 frames before the next press at the latest.
    A recording shows a press for as long as the game read it, often one frame: a build whose menu comes up a little later
    or reads the keys less often misses that tap and never reaches play."""
    from .simrun import parse_keys
    presses = parse_keys(schedule)
    out = []
    for i, (a, b, ks) in enumerate(presses):
        end = a + START_HELD - 1
        if i + 1 < len(presses):
            end = min(end, presses[i + 1][0] - 2)
        end = max(b, end)
        out.append(('%d-%d:%s' % (a, end, '+'.join(sorted(ks)))) if end != a else '%d:%s' % (a, '+'.join(sorted(ks))))
    return '; '.join(out)


def opening(got, seen):
    """The frame of the recording from which its passes are updates: where the speed test would open the count for the
    player's own last start key, whatever schedule the run itself presses. A pass that runs on its own between that key and
    regular play (a jingle after it) is update 1 in the emulator, so it is update 1 here too."""
    if seen['start']:
        return gate(seen['start'])
    before = [f for f in list(got['keys']) + got['unnamed'] if f < seen['play']]
    return max(before) if before else seen['play']


def gate(start):
    """The frame the speed test's update count opens at for this start schedule (nexclash/pace.py gate())."""
    from .pace import LONG_HOLD
    from .simrun import parse_keys
    from .pacerun import start_keys
    return max([(b if b is not None else a) + 1 if (b if b is not None else a) - a + 1 > LONG_HOLD else a
                for a, b, _ in parse_keys(start_keys(start))] or [0])


def route(got, start=None, updates=600, most=UPDATES_MOST):
    """The player's route from read()'s result, keyed to the pass count. start: the start schedule the run will use when it
    is not the recording's own (then the count opens where the recording's play starts). The count opens as the speed test
    opens it: at the first pass from the last start key on, or with `Pace state` bytes at their first change after it. It
    covers `updates`, more when the recording's busiest stretch lies later (up to `most`).
    -> dict(holds=[[update, [keys], updates held]], screen=[addr], want=[[byte]], updates, busy=(first, last), first=[keys],
    frames=(first, last), start=text) or dict(why=...)."""
    seen = inputs(got)
    if seen['play'] is None:
        return dict(why=seen['start_why'])
    if start is None and seen['start'] is None:
        return dict(why=seen['start_why'])
    opens = opening(got, seen)
    passes = got['passes']
    o = next((i for i, f in enumerate(passes) if f >= opens), len(passes))
    if got['state'] and got['state'][0]:
        o = next((i for i in range(o + 1, len(passes)) if got['state'][i] != got['state'][o]), len(passes))
    have = len(passes) - o - 1
    if have < 2 * BUSY_WINDOW:
        return dict(why='only %d passes in play in the recording' % max(have, 0))
    top = min(have, most)
    busiest = max(range(0, top - BUSY_WINDOW + 1), key=lambda i: (passes[o + i + BUSY_WINDOW] - passes[o + i], -i))
    n = min(top, max(updates, busiest + BUSY_WINDOW))
    holds, last = [], None
    for i in range(n):
        ks = sorted(got['between'][o + i + 1])          # read after pass o+i: pressed at update i+1 of a run
        if ks == last and ks:
            holds[-1][2] += 1
        elif ks:
            holds.append([i, ks, 1])
        last = ks
    if not holds:
        return dict(why='no named key in play')
    cols = signature([got['screen'][o + i] for i in range(n)])
    return dict(holds=holds, screen=['0x%04X' % SAMPLE[j] for j in cols], want=[[got['screen'][o + i][j] for j in cols]
                for i in range(n)], updates=n, busy=(busiest + 1, busiest + BUSY_WINDOW),
                first=holds[0][1] if holds[0][0] == 0 else [],
                frames=(passes[o], passes[o + n]), start=seen['start'] if start is None else start)


def signature(screens):
    """The CHECKED sample positions that tell where the player is: those that change, but rarely (a room, a score, lives: not
    a moving sprite, which a key read one pass later already moves)."""
    n = len(screens)
    changes = [sum(a[j] != b[j] for a, b in zip(screens, screens[1:])) for j in range(len(SAMPLE))]
    rare = max(2, n // 40)
    order = sorted((j for j in range(len(SAMPLE)) if changes[j]), key=lambda j: (changes[j] > rare, -changes[j]
                   if changes[j] <= rare else changes[j], j))
    order += [j for j in range(len(SAMPLE)) if not changes[j]]
    return order[:CHECKED]


def parted(rows, want, skip, allow=0.25, run=10):
    """The number of updates of a run that follow the recording: rows are the run's update records, their S<skip+j> the
    screen bytes want[i][j] stands for. Parted: `run` updates in a row with more than `allow` of those bytes different."""
    bad = 0
    n = min(len(rows), len(want))
    for i in range(n):
        off = sum(rows[i].get('S%d' % (skip + j)) != v for j, v in enumerate(want[i]))
        bad = bad + 1 if off > allow * len(want[i]) else 0
        if bad >= run:
            return i + 1 - run
    return n - bad


def apart(uo, ub, skip, count, allow=0.25):
    """The updates (from 1) at which the original and the build show different screens: more than `allow` of the `count` checked
    bytes (columns S<skip+j>) differ. A clock-driven enemy or shot can part two runs with the same keys for a while; the time
    of such a stretch says nothing of the build's speed. Slowness alone never parts them: both are compared by update."""
    return [i + 1 for i, (a, b) in enumerate(zip(uo, ub))
            if sum(a.get('S%d' % (skip + j)) != b.get('S%d' % (skip + j)) for j in range(count)) > allow * count]


def selfcheck():
    """A made-up program's recording (no replay): right keys at right passes, a several-rows read gives no key, a route that
    parts is seen, and a planted fault (the same route one pass late) is caught. -> [problem]."""
    bad = []
    want = lambda ok, what: None if ok else bad.append(what)            # noqa: E731

    def made(any_key=None, shift=0, lone=None):
        def replay(path, at, stop, on_read, on_pass):
            mem = bytearray(65536)
            for f in range(400):
                if f == 20:
                    on_read(f, 0xF7FE, 0xFF & ~4)           # '3'
                if f == 60:
                    on_read(f, 0xEFFE, 0xFF & ~1)           # '0'
                if f == any_key:
                    on_read(f, 0x00FE, 0xFE)                # every half-row: some key
                if 120 <= f < 200:
                    on_read(f, 0xDFFE, 0xFF & ~1)           # 'P' held
                if 200 <= f < 210:
                    on_read(f, 0xFBFE, 0xFF & ~1)           # 'Q'
                on_read(f, 0x001F, 0xE7)                    # no joystick: noise, never a key
                if f in (30, lone):
                    on_pass(f, mem)                         # a title pass, or a jingle's, on its own
                if f >= 100 and not f % 2:
                    mem[0x4000 + 13 * ((f + shift) // 2 % 40)] = f + shift & 0xFF
                    on_pass(f, mem)
            return 400, None
        return read('made', 0x8000, frames=400, replay=replay)

    got = made()
    seen = inputs(got)
    want(seen['play'] == 100 and seen['start'] == '20-24:3; 60-64:0' and seen['keys'] == ['P', 'Q'], 'inputs: %r' % seen)
    r = route(got, updates=140)          # a read in a pass's own frame, before it, belongs to the update before
    want(r.get('updates') == 140 and r['holds'] == [[9, ['P'], 40], [49, ['P', 'Q'], 1], [50, ['Q'], 5]], 'route: %r' % r.get('holds', r))
    hidden = inputs(made(any_key=80))
    want(hidden['start'] is None and 'several half-rows' in hidden['start_why'] and hidden['keys'] == ['P', 'Q'],
         'any-key read: %r' % hidden)
    want(inputs(made(any_key=61))['start'] == '20-24:3; 60-64:0', 'an any-key read beside a named key is that press')
    want(route(made(any_key=80)).get('why'), 'a route without start keys')
    want(route(made(any_key=80), start='20:3', updates=140).get('updates') == 140, 'the given start keys carry the route')
    got_ = held_long('20:3; 23:0; 100-180:ENTER')
    want(got_ == '20-21:3; 23-27:0; 100-180:ENTER', 'start taps held long enough, a release left between two: %r' % got_)
    want(r.get('first') == [], 'a key pressed at update 10 is not down before update 1: %r' % r.get('first'))
    other = route(made(lone=70), start='20:3', updates=140)         # planted fault of the old opening: one update out
    want(other.get('frames', (0,))[0] == 70 and other['holds'][0] == [10, ['P'], 40],
         'a lone pass after the player\'s last start key is update 1, whatever start schedule the run has: %r %r'
         % (other.get('frames'), other.get('holds')))
    rows = lambda w: [dict(('S%d' % (2 + j), v) for j, v in enumerate(x)) for x in w]       # noqa: E731
    want(parted(rows(r['want']), r['want'], 2) == 140, 'a run that follows was called parted')
    wrong = [x if i < 50 else [v ^ 0x55 for v in x] for i, x in enumerate(r['want'])]
    want(parted(rows(wrong), r['want'], 2) == 50, 'a route that parts at update 51: %d' % parted(rows(wrong), r['want'], 2))
    want(apart(rows(wrong), rows(r['want']), 2, len(r['screen'])) == list(range(51, 141)), 'two runs that part at update 51')
    want(apart(rows(r['want']), rows(r['want']), 2, len(r['screen'])) == [], 'two equal runs were called apart')
    late = route(made(shift=2), updates=140)                # planted fault: the screens of another game
    want(parted(rows(late['want']), r['want'], 2) < 40, 'the planted fault (another screen) was not caught')
    return bad


if __name__ == '__main__':
    import sys
    problems = selfcheck()
    print('recorded: %s' % ('OK' if not problems else '; '.join(problems)))
    sys.exit(1 if problems else 0)
