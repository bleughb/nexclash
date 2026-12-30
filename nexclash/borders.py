"""Does the game change the border's colour WHILE the beam draws it, frame after frame? (survey finding; hooks for simrun)

    python -m nexclash.borders REC.rzx [--stop N]     a whole recording, borders only (about 10,000 frames a second: the survey
                                                      reads its first 15,000 frames, an effect may come later); no arguments: selfcheck

A border picture (split colours, bars, a horizon, a scrolling text) exists only in time with the beam: no preview and no screenshot
of memory shows it, and added hook time, another CPU speed or missing contention moves or breaks it. Two answers:
- TIMED: the program writes to the border port on the same lines as in the frame before, whatever the colours (bars whose colours
  scroll are timed too), or its colour changes stay on their lines although other writes move (a beeper tune beside a split).
- MOVING: two or more changes come back within NEAR lines with the same colours: star fields, moving pictures, but also the stripes a
  beeper routine leaves. A reason to look, not an alarm. In a frame of more than DENSE changes half of them must come back: a sound
  effect that writes hundreds of random colours has two alike by chance (star fields: 100 to 250 changes, few alike).
Either needs RUN frames in a row; a share of all frames would miss an effect of one screen. Left out: a tape loader (READS port reads a
frame), the ROM's SAVE, and frames whose changes all fall above or below the visible picture. Limits: a custom loader that reads the
tape fewer than READS times a frame counts as a pattern; an effect shown every second frame only is not seen.
"""
import collections

RUN = 10                    # frames in a row
NEAR = 2                    # lines a change of a MOVING pattern may drift between two frames
READS = 200                 # port reads in a frame: a loader polls the EAR bit, a game reads its keys
DENSE = 312                 # changes in a frame: one a line
TOP, BOTTOM = -48, 240      # lines a television shows (0 = the first line of the picture)
SAVE = (0x04C2, 0x0556)     # the ROM's SA-BYTES
OUT_T = 11                  # OUT (n),A: on_out comes before the instruction's time is counted


def steady(a, b):
    """The same number of lines, each within one of its partner."""
    return len(a) == len(b) and all(abs(x - y) <= 1 for x, y in zip(a, b))


class Tracker:
    """simrun hooks: on_sim, on_out, on_frame."""

    def __init__(self):
        self.sim, self.first, self.line = None, 14336, 224
        self.colour, self.now, self.last, self.outs, self.old = None, [], [], [], []
        self.n = self.tape = 0
        self.runs = {'timed': [0, 0, 0, 0], 'moving': [0, 0, 0, 0]}          # now, longest, the frame it ended, frames in all
        self.pcs, self.rows = collections.Counter(), collections.Counter()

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
        """A loader or the ROM's SAVE ran in this frame: its stripes are the tape's signal."""
        tr, mem = getattr(self.sim, 'tracer', None), self.sim.memory
        fr, i = getattr(tr, 'frames', None), getattr(tr, 'frame_index', -1)
        reads = fr[i].end - fr[i].start if fr and 0 <= i < len(fr) else 0
        return reads >= READS or (SAVE[0] <= self.sim.registers[24] < SAVE[1]
                                  and (len(mem) == 0x10000 or bool(getattr(mem, 'o7ffd', 0) & 16)))

    def on_frame(self, n):
        self.n += 1
        now, last, outs, old = self.now, self.last, self.outs, self.old
        self.now, self.last, self.outs, self.old = [], now, [], outs
        got = {'timed': False, 'moving': False}
        if len(now) >= 2 and any(TOP <= c[0] < BOTTOM for c in now):
            if self.on_tape():
                self.tape += 1
            else:
                got['timed'] = steady(outs, old) or steady([c[0] for c in now], [c[0] for c in last])
                was = collections.defaultdict(list)
                for c in last:
                    was[c[1:3]].append(c[0])
                same = sum(any(abs(c[0] - o) <= NEAR for o in was[c[1:3]]) for c in now)
                got['moving'] = same >= 2 and (len(now) <= DENSE or 2 * same >= len(now))
        for k, yes in got.items():
            r = self.runs[k]
            r[0] = r[0] + 1 if yes else 0
            r[3] += yes
            if r[0] > r[1]:
                r[1], r[2] = r[0], n
        if got['timed']:
            self.pcs.update(c[3] for c in now if c[3] is not None)
            self.rows.update(c[0] for c in now if TOP <= c[0] < BOTTOM)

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

    def play(frame, frames=30, big=False, pc=0x8000, reads=0):
        t, sim = Tracker(), Sim(big)
        if reads:
            span = type('Frame', (), {'start': 0, 'end': reads})
            sim.tracer = type('Tr', (), {'frames': [span], 'frame_index': 0})()
        t.on_sim(sim)
        sim.registers[24] = pc
        for f in range(frames):
            for line, colour in frame(f):
                sim.registers[25] = t.first + line * t.line
                t.on_out(0x8000, 0xFE, colour, sim.memory)
            t.on_frame(f)
        return t
    split = lambda f: [(0, 1), (100, 2)]                                                        # noqa: E731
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
        ('nine frames in a row', None, dict(frame=lambda f: split(f) if f % 11 else [(20, 5)])),
        ('all above the visible picture', None, dict(frame=lambda f: [(-60, 1), (-55, 2)])),
        ('a loader', None, dict(frame=split, reads=READS)),
        ('a game that reads its keys often', 'timed', dict(frame=split, reads=READS - 1)),
        ("the ROM's SAVE", None, dict(frame=split, pc=SAVE[0])))
    bad = []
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
