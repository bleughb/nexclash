"""Does the game change the border's colour WHILE the beam draws it, frame after frame? (survey finding; hooks for simrun)

    python -m nexclash.borders REC.rzx [--stop N]     a whole recording, borders only (about 10,000 frames a second: the survey
                                                      reads its first 15,000 frames, an effect may come later); no arguments: selfcheck

A border picture (split colours, bars, a horizon, a scrolling text) exists only in time with the beam: no preview and no screenshot
of memory shows it, and added hook time, another CPU speed or missing contention moves or breaks it. Two answers:
- TIMED: the program writes to the border port on the same lines as in the picture before, whatever the colours (bars whose colours
  scroll are timed too), or its colour changes stay on their lines although other writes move (a beeper tune beside a split).
  The picture before may be up to GAP frames old: a game that draws once in two to four frames draws its border then. Two pictures that
  take turns count too: each is like the last but one, all the time. An older picture is weaker evidence than the frame before: only
  the lines where the colour changes count then, not the writes (a sound's thousand writes a frame fall on the same lines by chance).
- MOVING: two or more changes come back within NEAR lines with the same colours: star fields, moving pictures, but also the stripes a
  beeper routine leaves. A reason to look, not an alarm. In a frame of more than DENSE changes, and against an older picture, half of
  them must come back: a sound effect in random colours has two alike by chance (star fields: 100 to 250 changes, few alike).
Either needs RUN such frames in a row; a share of all frames would miss an effect of one screen. Left out: a tape loader, the ROM's
SAVE, and frames whose changes all fall above or below the visible picture. A loader is known by READS port reads in a frame, or by
the tape's signal in what it reads: one port over and over, only the EAR bit changing. What it drew while it waited for the signal is
taken back, and it stays a loader in the pauses, as long as it polls. Limit: a loader that never gets a signal is not told from a game.
"""
import collections

RUN = 10                    # frames in a row
NEAR = 2                    # lines a change of a MOVING pattern may drift between two frames
GAP = 4                     # frames between two pictures of the effect, at most
READS = 200                 # port reads in a frame: a loader polls the EAR bit, a game reads its keys
POLL, EDGES = 64, 16        # fewer reads: at least POLL, all alike but for the EAR bit, and that changes EDGES times (a pilot tone: 32)
EAR = bytes(b >> 6 & 1 for b in range(256))
KEYS = bytes(b & 0xBF for b in range(256))
DENSE = 312                 # changes in a frame: one a line
TOP, BOTTOM = -48, 240      # lines a television shows (0 = the first line of the picture)
SAVE = (0x04C2, 0x0556)     # the ROM's SA-BYTES
OUT_T = 11                  # OUT (n),A: on_out comes before the instruction's time is counted


def steady(a, b):
    """The same number of lines, each within one of its partner."""
    return len(a) == len(b) and all(abs(x - y) <= 1 for x, y in zip(a, b))


def polling(reads):
    """Is it one port read over and over (the EAR bit apart)?"""
    if len(reads) < POLL:
        return False
    keys = reads.translate(KEYS)
    return max(map(keys.count, set(keys))) >= 0.95 * len(keys)


def edges(reads):
    ear = reads.translate(EAR)
    return ear.count(b'\0\1') + ear.count(b'\1\0')


class Tracker:
    """simrun hooks: on_sim, on_out, on_frame."""

    def __init__(self):
        self.sim, self.first, self.line = None, 14336, 224
        self.colour, self.now, self.outs, self.past = None, [], [], []       # past: (frame, changes, writes) of the last two pictures
        self.n = self.tape = 0
        self.runs = {'timed': [[0, 0], 0, 0, 0], 'moving': [[0, 0], 0, 0, 0]}   # now (like the last, like the last but one), longest,
        #                                                                         the frame it ended, frames in all
        self.pcs, self.rows = collections.Counter(), collections.Counter()
        self.undo, self.loader = None, False              # what was counted when the polling began; the signal has come

    def on_sim(self, sim):
        self.sim = sim
        self.first, self.line = (14361, 228) if len(sim.memory) == 0x20000 else (14336, 224)

    def on_out(self, pc, port, value, mem):
        if port & 1:
            return
        self.write(self.sim.registers[25] + OUT_T, value & 7, pc)

    def write(self, t, c, pc=None):
        at = (t - self.first) // self.line
        self.outs.append(at)
        if self.colour is not None and c != self.colour:
            self.now.append((at, self.colour, c, pc))
        self.colour = c

    def on_tape(self):
        """A loader or the ROM's SAVE ran in this frame: its stripes are the tape's signal. Asked once a frame."""
        tr, mem = getattr(self.sim, 'tracer', None), self.sim.memory
        fr, i = getattr(tr, 'frames', None), getattr(tr, 'frame_index', -1)
        reads = bytes(tr.data[fr[i].start:fr[i].end]) if fr and 0 <= i < len(fr) else b''
        if not polling(reads):
            self.undo, self.loader = None, False
        elif not self.loader:
            if self.undo is None:
                self.undo = {k: [list(r[0])] + r[1:] for k, r in self.runs.items()}, self.pcs.copy(), self.rows.copy()
            if edges(reads) >= EDGES:
                self.loader = True
                self.runs, self.pcs, self.rows = self.undo
        return self.loader or len(reads) >= READS or (
            SAVE[0] <= self.sim.registers[24] < SAVE[1] and (len(mem) == 0x10000 or bool(getattr(mem, 'o7ffd', 0) & 16)))

    def on_frame(self, n):
        self.n += 1
        now, outs = self.now, self.outs
        self.now, self.outs = [], []
        tape, drawn = self.on_tape(), len(now) >= 2 and any(TOP <= c[0] < BOTTOM for c in now)
        if self.past and self.n - self.past[0][0] > GAP:
            self.past = []
        if drawn and tape:
            self.tape += 1
        got = {}
        for k, like in (('timed', self.steady), ('moving', self.near)):
            r = self.runs[k]
            hits = [drawn and not tape and len(self.past) > i and self.n - self.past[i][0] <= GAP
                    and like(now, outs, *self.past[i][1:], self.n - self.past[i][0] == 1) for i in (0, 1)]
            if drawn or not self.past:                      # a frame without a picture ends nothing before GAP frames are over
                r[0] = [n0 + 1 if yes else 0 for n0, yes in zip(r[0], hits)]
            got[k] = any(hits)
            r[3] += got[k]
            if max(r[0]) > r[1]:
                r[1], r[2] = max(r[0]), n
        if drawn and not tape:
            self.past = [(self.n, now, outs)] + self.past[:1]
        if got['timed']:
            self.pcs.update(c[3] for c in now if c[3] is not None)
            self.rows.update(c[0] for c in now if TOP <= c[0] < BOTTOM)

    @staticmethod
    def steady(now, outs, last, old, fresh):
        return fresh and steady(outs, old) or steady([c[0] for c in now], [c[0] for c in last])

    @staticmethod
    def near(now, outs, last, old, fresh):
        was = collections.defaultdict(list)
        for c in last:
            was[c[1:3]].append(c[0])
        same = sum(any(abs(c[0] - o) <= NEAR for o in was[c[1:3]]) for c in now)
        return same >= 2 and (fresh and len(now) <= DENSE or 2 * same >= len(now))

    def verdict(self):
        return next((k for k in ('timed', 'moving') if self.runs[k][1] >= RUN), None)

    def lines(self, js):
        """The survey's finding ([] when there is none); js['border'] always."""
        kind = self.verdict()
        js['border'] = {'frames': self.n, 'kind': kind, 'tape_frames': self.tape}
        for k, (_, best, end, total) in self.runs.items():
            js['border'][k] = {'frames': total, 'longest': best, 'ends': end}
        if not kind:
            return []
        _, best, end, total = self.runs[kind]
        if kind == 'timed':
            js['border'].update(lines=[min(self.rows), max(self.rows)], sites=['0x%04X' % p for p, _ in self.pcs.most_common(4)])
            return ['- BORDER TIMED TO THE BEAM: in %d of %d frames (%d in a row up to frame %d) the border changes colour on the same lines, '
                    'between lines %d and %d (0 = the first line of the picture%s). Such a border exists only in time with the '
                    'beam: a preview does not show it, and added hook time before the last OUT, another CPU speed or missing contention '
                    'moves or breaks it. Leave its timing alone, or replace it (a copper list), and compare the border itself. The whole recording: `python -m nexclash.borders`.' % (
                        total, self.n, best, end, *js['border']['lines'], '; OUT at ' + ', '.join(js['border']['sites'][:2]) if self.pcs else '')]
        return ['- Border patterns: in %d of %d frames (%d in a row up to frame %d) colour changes of the border come back a line or two '
                'away: a moving picture in the border (stars, a scroller), or only the stripes of a beeper sound. Look at those frames in '
                'an emulator: a border picture is lost when hooks change the timing. '
                'The whole recording: `python -m nexclash.borders`.' % (total, self.n, best, end)]


class _Kept(list):
    """The player's list of border writes, emptied (by a slice) before the frame hook runs: the whole frame's list is kept first."""
    full = ()

    def __setitem__(self, k, v):
        if isinstance(k, slice):
            self.full = list(self)
        list.__setitem__(self, k, v)


class Fast:
    """The same tracker on SkoolKit's fast player (simrun.play_rzx, frame_only): it lists a frame's border writes, not who made them."""
    frame_only = True

    def __init__(self):
        self.tracker, self.sim = Tracker(), None

    def on_sim(self, sim):
        self.sim = sim
        self.tracker.on_sim(sim)

    def on_frame(self, n):
        tr = self.sim.tracer
        if not isinstance(tr.border, _Kept):                # a segment's first frame is not seen
            tr.border = _Kept(tr.border)
            return
        ev = tr.border.full
        if ev:                                              # its first entry: the colour the frame began with
            self.tracker.colour = ev[0][1] & 7
        for t, v in ev[1:]:
            self.tracker.write(t, v & 7)
        self.tracker.on_frame(n)


def recording(path, stop=None):
    """-> (the finding's lines, survey.json's 'border')."""
    from . import simrun
    h, js = Fast(), {}
    simrun.play_rzx(path, h, stop=stop)
    return h.tracker.lines(js), js['border']


def selfcheck():
    """Made-up frames, each case with its answer."""
    import random
    rng = random.Random(1)
    class Sim:
        def __init__(self, big):
            self.memory, self.registers = bytearray(0x20000 if big else 0x10000), [0] * 32

    def play(frame, frames=30, big=False, pc=0x8000, reads=None):
        t, sim = Tracker(), Sim(big)
        sim.tracer = tr = type('Tr', (), {'frames': [], 'frame_index': -1, 'data': b''})()
        t.on_sim(sim)
        sim.registers[24] = pc
        for f in range(frames):
            got = reads(f) if reads else b''
            tr.frames.append(type('Frame', (), {'start': len(tr.data), 'end': len(tr.data) + len(got)}))
            tr.data += got
            tr.frame_index += 1
            for line, colour in frame(f):
                sim.registers[25] = t.first + line * t.line
                t.on_out(0x8000, 0xFE, colour, sim.memory)
            t.on_frame(f)
        return t
    split = lambda f: [(0, 1), (100, 2)]                                                        # noqa: E731
    tape = lambda f: bytes(0xBF | (i // 4 & 1) << 6 for i in range(166))                        # noqa: E731 - 41 edges
    far = lambda f: (f * 37) % 90                                                               # noqa: E731
    cases = (
        ('a split', 'timed', dict(frame=split)),
        ('a split, 128K', 'timed', dict(frame=split, big=True)),
        ('bars whose colours scroll', 'timed', dict(frame=lambda f: [(8 * i, (i + f) & 7) for i in range(20)])),
        ('colours that repeat: fewer changes, the same writes', 'timed',
         dict(frame=lambda f: [(8 * i, (i >> 1) + (f * 3 + i) % 4 & 7) for i in range(12)])),
        ('a split beside a tune that writes one colour', 'timed',
         dict(frame=lambda f: [(0, 1), (100, 2)] + [(110 + far(f) + 9 * i, 2) for i in range(4)])),
        ('stars, 2 lines a frame', 'moving', dict(frame=lambda f: [(2 * f, 7), (2 * f + 1, 0), (2 * f + 60, 7), (2 * f + 61, 0)])),
        ('noise', None, dict(frame=lambda f: [(far(f) + 11 * i * i, i & 7) for i in range(4)])),
        ('a sound of 900 random colours', None, dict(frame=lambda f: [(i / 3, rng.randrange(8)) for i in range(900 + f % 2)])),
        ('a scroller of 500 changes', 'moving', dict(frame=lambda f: [((i >> 1) + 2 * f % 60, (i >> 1) + i * 3 & 7) for i in range(500)])),
        ('one change a frame', None, dict(frame=lambda f: [(50, f & 1)])),
        ('nine frames in a row, then none', None, dict(frame=lambda f: split(f) if f % 15 < 10 else [], frames=60)),
        ('all above the visible picture', None, dict(frame=lambda f: [(-60, 1), (-55, 2)])),
        ('every second frame', 'timed', dict(frame=lambda f: [] if f & 1 else split(f))),
        ('every fourth frame', 'timed', dict(frame=lambda f: [] if f & 3 else split(f), frames=60)),
        ('every fifth frame', None, dict(frame=lambda f: [] if f % 5 else split(f), frames=90)),
        ('two pictures in turn', 'timed', dict(frame=lambda f: split(f) if f & 1 else [(20, 3), (60, 4), (150, 5)])),
        ('a loader that reads all the time', None, dict(frame=split, reads=lambda f: bytes([0xBF]) * READS)),
        ('a slow loader', None, dict(frame=split, reads=tape)),
        ('a slow loader, silent before and in a pause', None,
         dict(frame=split, reads=lambda f: tape(f) if 20 <= f < 40 or f > 60 else bytes([0xBF]) * 166, frames=90)),
        ('a border after the loader', 'timed', dict(frame=split, reads=lambda f: tape(f) if f < 20 else bytes([0xBF]) * 9, frames=40)),
        ('a border before the loader', 'timed', dict(frame=split, reads=lambda f: tape(f) if f > 20 else bytes([0xBF]) * 9, frames=40)),
        ('a game that waits for a key', 'timed', dict(frame=split, reads=lambda f: bytes([0xBF]) * (READS - 1))),
        ('a game that reads keys and a joystick', 'timed', dict(frame=split, reads=lambda f: bytes([0xBF, 0x00]) * 80)),
        ("the ROM's SAVE", None, dict(frame=split, pc=SAVE[0])))
    hooks = {h for h in ('on_sim', 'before', 'after', 'on_read', 'on_write', 'on_interrupt', 'on_frame', 'on_out') if hasattr(Tracker(), h)}
    bad = [] if hooks == {'on_sim', 'on_out', 'on_frame'} else ['border finding: an attribute is taken for a hook of simrun: %s' % sorted(hooks)]
    for name, want, how in cases:
        t, js = play(**how), {}
        if len(t.lines(js)) != bool(want) or js['border']['kind'] != want:
            bad.append('border finding, %s: %r, wanted %r (%r)' % (name, js['border']['kind'], want, t.runs))
    return bad


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.borders', description=__doc__.split('\n')[0])
    ap.add_argument('rzx', nargs='*')
    ap.add_argument('--stop', type=int, help='stop after N frames')
    a = ap.parse_args(argv)
    if not a.rzx:
        faults = selfcheck()
        print('\n'.join(faults) or 'borders: OK')
        return bool(faults)
    for path in a.rzx:
        said, js = recording(path, a.stop)
        print('%s: %s' % (path, said[0][2:] if said else 'no border effect in %d frames%s' % (
            js['frames'], ' (%d of a loader or a SAVE)' % js['tape_frames'] if js['tape_frames'] else '')))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
