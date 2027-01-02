"""Do the start keys reach play by luck of the frame? Each press of `Pace start` is made a few frames earlier and later in a free
run of the original; where the screen at the same point of play is another one, the press sits on the edge of a screen (or is one
too many), and a build that is a few frames off would play a different game from the original.

    python -m nexclash.startshift SNAPSHOT "20-30:1; 700-724:X" [PASS_ADDRESS]
    python -m nexclash.startshift --selfcheck

A warning, not a fault: a game with a clock or random numbers from the start can differ by itself. Then look at both screens.
"""
import sys

from . import designsim as sim, simrun

SHIFT = 4           # frames a press is moved each way
AFTER = 150         # frames past the last press before the screens are compared
PASSES = 200        # frames over which the passes are counted
DIFFER = 0.4        # share of the drawn bitmap bytes that differ: play begins elsewhere
MOST = 16           # presses tried


def _frames(m, keys, n):
    """n frames, in the simulator's own loop (no tracer per instruction: 0.4 ms a frame)"""
    ft = m.times[1]
    for _ in range(n):
        m.keys(*keys())
        m.t0 = m.base
        while (left := ft - (sim.T(m) - m.t0)) > 0:
            m.sim.exec_frame(max(1, int(left) // 16), None, None)
        m.base += int(m.R[sim.CLOCK])
        m.R[sim.CLOCK] = 0
        m.t0 = m.base
        m.frame += 1
        m.irq(None)


def _run(start, schedule, stops, passed=None):
    """start: a state (copied); -> ([the bitmap at each frame of `stops`], passes of `passed` in the PASSES frames after the last)"""
    m = start.copy()

    def keys():
        return sorted(simrun.held_at(schedule, m.frame - start.frame))
    screens, at = [], 0
    for stop in stops:
        _frames(m, keys, stop - at)
        at = stop
        screens.append(bytes(m.scr()[:6144]))
    count = [0]
    if passed is not None:
        def hit(f, q):
            count[0] += 1
            return False
        sim.play(m, PASSES, (passed,), hit, keys=lambda f: sorted(simrun.held_at(schedule, stops[-1] + f)))
    return screens, count[0]


def difference(a, b):
    drawn = sum(1 for x, y in zip(a, b) if x or y)
    return sum(x != y for x, y in zip(a, b)) / max(64, drawn)


def check(m, start, passed=None):
    """m: the state the start keys are pressed from; start: the `Pace start` text -> lines of warnings"""
    schedule = simrun.parse_keys(start)
    if not schedule or any(b is None for _, b, _ in schedule):
        return []
    end = max(b for _, b, _ in schedule) + AFTER
    near = [end + d for d in range(-SHIFT, SHIFT + 1)]
    screens, count = _run(m, schedule, near, passed)
    count_at = count                      # counted after near[-1]
    out = []
    for i, (a, b, keys) in enumerate(schedule[:MOST]):
        for d in (-SHIFT, SHIFT):
            if a + d < 0:
                continue
            moved = schedule[:i] + [(a + d, b + d, keys)] + schedule[i + 1:]
            (screen,), n = _run(m, moved, [end + max(0, d)], passed)
            off = min(difference(screen, s) for s in screens)
            what = 'start key %s at frame %d, pressed %d frames %s' % ('+'.join(sorted(keys)), a, abs(d), 'later' if d > 0 else 'earlier')
            if off > DIFFER:
                out.append('%s: play begins elsewhere (%d %% of the drawn screen differs)' % (what, round(100 * min(1, off))))
                break
            if passed is not None and abs(n - count_at) > max(3, count_at // 10):
                out.append('%s: %d passes in %d frames of play, not %d' % (what, n, PASSES, count_at))
                break
    return out


def dead_keys(m, start, keys, settles=(250, 900), hold=200, every=25):
    """m: the state the start keys are pressed from; start: the `Pace start` text; keys: the play keys -> those that change nothing on the
    screen: after the start keys each is held alone and compared with the same run without it, at two moments (one may be a title or a pause)."""
    schedule, dead = simrun.parse_keys(start), list(keys)
    last = max([a if b is None else b for a, b, _ in schedule] or [0])
    for settle in settles:
        begin = last + settle
        stops = range(begin, begin + hold + 1, every)
        idle, _ = _run(m, schedule, stops)
        dead = [k for k in dead if _run(m, schedule + [(begin, begin + hold, frozenset(k.split('/')[0].split('+')))], stops)[0] == idle]
        if not dead:
            break
    return dead


def selfcheck():
    """Planted: a game that fills the screen with a byte of its own wait counter (the frame of the press decides), and one that always
    fills it the same. -> list of failures"""
    bad = []
    head = bytes((0x21, 0, 0, 0x23, 0x01, 0xFE, 0x7F, 0xED, 0x78, 0x1F, 0x38, 0xF7))        # count until SPACE
    fill = bytes((0x21, 0, 0x40, 0x77, 0x11, 1, 0x40, 0x01, 0xFF, 0x17, 0xED, 0xB0, 0x18, 0xFE))
    for what, pick, want in (('a fixed screen', (0x3E, 0xFF, 0x00), False), ('a screen by the frame', (0x7C, 0xF6, 0x01), True)):
        m = sim.M(bytearray(sim.SIZE), [0] * 29, 0, False)
        m.poke(0x8000, *(head + bytes(pick) + fill))
        m.R[sim.PC] = 0x8000
        got = check(m, '20-30:SPACE')
        if bool(got) != want:
            bad.append('startshift, %s: %s' % (what, got))
    m = sim.M(bytearray(sim.SIZE), [0] * 29, 0, False)           # waits for SPACE, then draws what the row of SPACE reads: M moves it, O (another row) never
    m.poke(0x8000, *(bytes((0x01, 0xFE, 0x7F, 0xED, 0x78, 0x1F, 0x38, 0xF8, 0xED, 0x78, 0xE6, 0x1F, 0x32, 0, 0x40, 0x18, 0xF7))))
    m.R[sim.PC] = 0x8000
    for start, want in (('20-30:SPACE', ['O']), ('', ['O', 'M'])):
        got = dead_keys(m, start, ['O', 'M'], settles=(40,), hold=50)
        if got != want:
            bad.append('startshift, keys that change nothing after %r: %s' % (start, got))
    return bad


def main(argv):
    if argv == ['--selfcheck']:
        bad = selfcheck()
        print('startshift selfcheck: %s' % ('; '.join(bad) or 'ok'))
        return 1 if bad else 0
    if len(argv) < 2:
        print(__doc__)
        return 2
    from skoolkit.snapshot import Snapshot
    bad = check(sim.load(Snapshot.get(argv[0])), argv[1], int(argv[2], 0) if len(argv) > 2 else None)
    print('\n'.join(bad) or 'the start keys reach the same screen a few frames earlier and later')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
