"""Design check step "start": the start keys really lead into play, on the ORIGINAL, before anything is built. The look, the speed test and
the emulator runs of the build all begin with them (`- Pace start:` in the notes takes the same text).

The design.json field "start": "20-30:SPACE; 200-210:1" (frames counted from the reference snapshot; also "SPACE then 1"), or
{"keys": the same, "frames": how long play may take to begin after the last key (900)}. "" when the snapshot stands in play.
The program runs free with these keys and none after them. In the last quarter of the run the main loop ("loop"; without it, any of
"draws") must pass at least every EVERY frames (half the quarter when that is less), a figure must be drawn, and "in_play" be true where the design has it: a design whose
game shows a demo that draws the same way needs "in_play" for this to tell the two apart.

Without the field: CANNOT SAY, with the recording's own keys up to its first moment of play, tried the same way.

Two more questions, a FAULT whatever the keys do:
- "in_play" true when no game is played: in a free run from the snapshot with no key (the menu), or in a frame of the recording that
  shows one of that run's menu screens again (after a game). Asked only when the start needs a key.
- a snapshot that stands in the ROM (a PAUSE, a key wait): ROM code runs before the game does. The design says how the build starts:
  "rom_start": "..". The snapshot is the one a player starts from ("snapshot" in the design, --snapshot, the runner's own), else the
recording's.
"""
from . import designsim as sim
from .designfile import num

AFTER, EVERY = 900, 50
MENU, SAME, DOTS = 1500, 0.9, 200                        # frames run with no key; share of set bytes alike: a menu screen again; bytes set


def schedule(text):
    """-> [(first frame, last frame, {keys})]"""
    from .pacerun import start_keys
    from .simrun import parse_keys
    rows = [(a, b, set(ks)) for a, b, ks in parse_keys(start_keys(text))]
    if any(b is None for _, b, _ in rows):
        raise ValueError('a start key needs its last frame too: %s' % text)
    return rows


def tried(d, text, after=AFTER, state=None):
    """The original from `state` (default: the first recording's snapshot) with these keys -> (in play or not, what was seen, end state)"""
    rows = schedule(text)
    end = max([b for _, b, _ in rows] or [0]) + 1
    total = end + after
    tail = total - max(after // 4, 1)
    loop = {num(d.conf.data['loop'])} if 'loop' in d.conf.data else set()
    draws, in_play = set(d.conf.draw_at), getattr(d.conf, 'in_play', None)
    passes, drawn, play = [tail], [0], []
    m = state or sim.openstart(d.recs[0]).copy()

    def hit(f, q):
        if f < tail:
            return
        pc = q.reg('pc')
        if pc in (loop or draws):
            passes.append(f)
            if in_play:
                play.append(bool(in_play(q)))
        drawn[0] += pc in draws

    def keys(f):
        return sorted(k for a, b, ks in rows if a <= f <= b for k in ks)
    e = sim.play(m, total, loop | draws, hit, keys=keys)
    gap = max(b - a for a, b in zip(passes, passes[1:] + [total]))
    lack = ['it ended early: %s' % e] if e else []
    lack += ['the loop stood still for %d frames' % gap] if gap > min(EVERY, (total - tail) // 2) else []
    lack += [] if drawn[0] else ['no figure was drawn']
    lack += ['"in_play" was true at %d of %d passes' % (sum(play), len(play))] if in_play and sum(play) * 2 < len(play) + 1 else []
    return not lack, '%d passes and %d draws in the last %d of %d frames%s' % (
        len(passes) - 1, drawn[0], total - tail, total, '; ' + ', '.join(lack) if lack else ''), m


def first_play(d):
    """The frame of the first recording's first moment of play, or None"""
    in_play, got = getattr(d.conf, 'in_play', None), []

    def hit(n, m):
        if not in_play or in_play(m):
            got.append(n)
            return True
    sim.walk(d.recs[0], sorted(d.conf.draw_at), hit)
    return got[0] if got else None


def own_keys(path, stop):
    """The keys the recording pressed in its first `stop` frames, as rzx.start_keys gives them, on this checker's own machine (a Pentagon too)"""
    from . import rzx
    per, old = {}, sim.M.read_port

    def read_port(m, registers, port):
        v = old(m, registers, port)
        ks = rzx.keys_of_read(port, v)
        if ks:
            per.setdefault(m.frame, set()).update(ks)
        return v
    sim.M.read_port = read_port
    try:
        sim.walk(path, (), None, last=stop)
    finally:
        sim.M.read_port = old
    return rzx.key_schedule(sorted(per.items()))


def start_state(d):
    """The state a player starts from: the design's or the runner's snapshot, else the recording's own"""
    return sim.openstart(d.start_file or d.recs[0]).copy()


def menu_run(d):
    """MENU frames of the original with no key -> (frames "in_play" held, the first, screens seen)"""
    in_play = d.conf.in_play
    true, screens = [], []
    m = start_state(d)

    def each(n, q):
        if in_play(q):
            true.append(n)
        if n >= 100 and n % 50 == 0:
            screens.append(q.scr()[:6144].copy())
    sim.play(m, MENU, (), None, each=each)
    return len(true), true[0] if true else None, [s for s in screens if (s != 0).sum() >= DOTS]


def again(d, screens):
    """-> [frames of the recordings that show a menu screen and have "in_play"] (d.shots: screens kept by a replay already made)"""
    out = []
    for r in d.recs:
        for n, now in d.shots(r):
            if any(((now[lit] == s[lit]).mean() >= SAME) for s in screens for lit in [(s != 0) | (now != 0)]):
                out.append(n)
    return out


def menu_play(d, rows):
    """-> words why "in_play" is wrong, or None"""
    if getattr(d.conf, 'in_play', None) is None or not rows:
        return None
    n, first, screens = menu_run(d)
    if n >= 3:
        return '"in_play" is true with no game played: %d of %d frames from the snapshot with no key (first: frame %d)' % (n, MENU, first)
    later = again(d, screens) if screens else []
    if len(later) >= 3:
        return '"in_play" is true with no game played: the menu screen is back in the recording (frames %s)' % ', '.join(map(str, later[:4]))
    return None


def in_rom(d, rows):
    """-> (PC of the snapshot, ROM addresses run before the game, where it begins or None), or None for a snapshot in the game, or one
    taken in an interrupt or a ROM call that returns by itself within a frame"""
    m = start_state(d)
    pc0 = m.reg('pc')
    if pc0 >= 0x4000:
        return None
    seen, begins, back = set(), [], []
    sim.play(m.copy(), 1, range(0x4000, 0x10000), lambda f, q: back.append(1) or True)
    if back:
        return None

    def hit(f, q):
        pc = q.reg('pc')
        if pc < 0x4000:
            seen.add(pc)
            return False
        begins.append(int(pc))
        return True

    def keys(f):
        return sorted(k for a, b, ks in rows if a <= f <= b for k in ks)

    sim.play(m, max([b for _, b, _ in rows] or [0]) + AFTER, range(0x10000), hit, keys=keys)
    return pc0, len(seen), begins[0] if begins else None


def before(d, rows):
    """-> (FAULT words, words for an answered one)"""
    bad, said = [], []
    got = in_rom(d, rows)
    if got:
        words = 'the snapshot stands in the ROM (PC 0x%04X): %d ROM addresses run before the game begins%s' % (
            got[0], got[1], ' at 0x%04X' % got[2] if got[2] is not None else ' (it never did)')
        answer = str(d.conf.data.get('rom_start', '')).strip()
        (said if answer and got[2] is not None else bad).append(words + ('; "rom_start": ' + answer if answer else '; the design says in "rom_start" how the build starts'))
    why = menu_play(d, rows)
    if why:
        bad.append(why)
    return bad, said


def run(d, plant):
    if not d.recs:
        return d.say(None, 'start', 'no recording: its snapshot is where the keys begin')
    q = d.conf.data.get('start')
    if q is None:
        n = first_play(d)
        if n is None:
            return d.say(None, 'start', 'the design has no "start", and the recording never draws a figure in play')
        text = own_keys(d.recs[0], n + 1) if n > 1 else ''
        ok, seen, _ = tried(d, text, AFTER + max(0, n - max([b for _, b, _ in schedule(text)] or [0])))         # play may begin long after the last key
        bad, said = before(d, schedule(text))
        return d.say(False if bad else None, 'start', ''.join(x + ' | ' for x in bad + said) +
                     'the design has no "start" (the start keys). The recording is in play at frame %d; its own keys up to there %s: "%s" (%s)' % (
                         n, 'lead into play' if ok else 'do NOT lead into play in a free run', text, seen))
    text, after = (q, AFTER) if isinstance(q, str) else (q['keys'], int(q.get('frames', AFTER)))
    if plant:
        rows = schedule(text)
        if not rows:
            return d.say(None, 'start', 'no start key: nothing to plant with')
        ok, seen, _ = tried(d, '', max(b for _, b, _ in rows) + 1 + after, start_state(d))
        return d.say(not ok, 'start', 'planted fault %s: the same run without the start keys: %s' % ('MISSED' if ok else 'CAUGHT', seen))
    ok, seen, m = tried(d, text, after, start_state(d))
    d.sheet([d.img(m.scr())], 1, 'start.png', ['after the start keys'])
    bad, said = before(d, schedule(text))
    return d.say(ok and not bad, 'start', ''.join(x + ' | ' for x in bad + said) + '"%s": %s -> start.png' % (text, seen))
