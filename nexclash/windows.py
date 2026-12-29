"""`python -m nexclash.windows ENGINE ORIGINAL.z80 REC.rzx A-B[,C-D...] [--warm N]` - the verify's own judge over windows of a
recording. Shared plumbing, no game in it.

A window script written for one game drove the engine's checker its own way (another start, other places skipped) and then
judged the same pass differently from `selftest --verify`. This is the one way: the engine's Checker, fed by the same replay
call the verify makes (nexclash/rzx.trace at the engine's PCS), frames numbered as the verify numbers them. The places of a
window and of WARM frames before it are judged; only what fails from the window's first frame on counts. The frames before are
replayed without the build, so a late window costs little. Not for a checker that needs the frames before them all (a figure
loaded once): raise --warm.
Exit 0: nothing failed in any window; 1: a failure; 2: this engine's checker cannot be run this way.
"""
import argparse
import collections
import importlib
import sys

WARM = 100          # frames judged before a window and not counted: the checker's picture in hand starts somewhere


def parse(text):
    out = sorted(tuple(int(v) for v in part.split('-')) for part in text.replace(' ', '').split(',') if part)
    if not out or any(len(w) != 2 or w[0] > w[1] or w[0] < 0 for w in out):
        raise ValueError('windows are FIRST-LAST frames, comma-separated: %r' % text)
    return out


def judge(engine, patch, rzx_path, windows, warm=WARM, trace=None):
    """engine: a module with Checker(patch) (on_pc(pc, sim), result() -> (Counter, {failure: [(frame, ...)]}), failures end
    in '!') and PCS. -> [(first, last, {failure: count}, {failure: examples})], one pass of the recording for all windows."""
    if trace is None:
        from .rzx import trace
    runs = [dict(a=a, b=b, chk=engine.Checker(patch), base=None) for a, b in windows]
    frame = [0]

    def fails(chk):
        return collections.Counter({k: n for k, n in chk.c.items() if k.endswith('!')})

    def open_(r):                   # the window's first frame: what failed in the warm-up is not the window's
        if r['base'] is None and frame[0] >= r['a']:
            r['base'] = fails(r['chk'])
            r['chk'].ex.clear()

    def on_pc(pc, sim):
        for r in runs:
            if r['a'] - warm <= frame[0] <= r['b']:
                open_(r)
                r['chk'].on_pc(pc, sim)

    def frame_end(sim):
        frame[0] += 1
        for r in runs:
            end = getattr(r['chk'], 'frame_end', None)
            if end:
                end(sim)
            else:
                r['chk'].frame = frame[0]
            if 'done' not in r and frame[0] > r['b']:
                open_(r)
                r['done'] = fails(r['chk']) - r['base'], {k: list(v) for k, v in r['chk'].ex.items() if k.endswith('!')}
    n, err = trace(rzx_path, engine.PCS, on_pc, stop=max(r['b'] for r in runs) + 1, on_frame_end=frame_end)
    out = []
    for r in runs:
        if 'done' not in r:         # the recording ended inside or before the window
            open_(r)
            base = r['base'] if r['base'] is not None else fails(r['chk'])
            r['done'] = fails(r['chk']) - base, {k: list(v) for k, v in r['chk'].ex.items() if k.endswith('!')}
            if n <= r['a'] or err:
                r['done'][0]['replay stopped!'] += 1
                r['done'][1]['replay stopped!'] = [(n, err or 'the recording ends before the window')]
        out.append((r['a'], r['b'], dict(r['done'][0]), r['done'][1]))
    return out


def lines(res):
    return ['window %d-%d: %s' % (a, b, 'clean' if not bad else '; '.join('%s %d %s' % (k, bad[k], ex.get(k, '')[:2] or '')
                                                                       for k in sorted(bad))) for a, b, bad, ex in res]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('engine'), ap.add_argument('snapshot'), ap.add_argument('rzx'), ap.add_argument('windows')
    ap.add_argument('--warm', type=int, default=WARM)
    a = ap.parse_args(argv)
    from . import z80tonex as zt
    engine = importlib.import_module('nexclash.' + a.engine)
    if not (hasattr(engine, 'Checker') and hasattr(engine, 'PCS') and hasattr(engine.Checker, 'on_pc') and hasattr(engine, 'Patch')):
        print('windows: nexclash/%s.py has no Checker.on_pc with PCS: run its verify (selftest --game ... --verify)' % a.engine)
        return 2
    patch = engine.Patch()
    patch.apply(zt.Z80Snapshot(a.snapshot))
    res = judge(engine, patch, a.rzx, parse(a.windows), a.warm)
    print('\n'.join(lines(res)))
    return 1 if any(bad for _, _, bad, _ in res) else 0


def selfcheck():
    """-> failures: a fault inside a window is found, one in the warm-up or after it is not; frames as the verify counts them"""
    class Checker:
        def __init__(self, faults):
            self.faults, self.c, self.ex, self.frame = faults, collections.Counter(), collections.defaultdict(list), 0

        def frame_end(self, sim):
            self.frame += 1

        def on_pc(self, pc, sim):
            self.c['places'] += 1
            if self.frame in self.faults:
                self.c['wrong!'] += 1
                self.ex['wrong!'].append((self.frame,))

    class Engine:
        PCS = (1,)

        def __init__(self, faults):
            self.Checker = lambda patch: Checker(faults)

    def trace(frames):
        def run(path, pcs, on_pc, stop=None, on_frame_end=None):
            n = min(frames, stop)
            for _ in range(n):
                on_pc(1, None)
                on_frame_end(None)
            return n, None
        return run
    bad = []
    for what, faults, windows, frames, want in (
            ('a planted fault inside', (250,), '200-300', 1000, [1]), ('in the warm-up only', (150,), '200-300', 1000, [0]),
            ('after it', (301,), '200-300', 1000, [0]), ('its first and last frame', (200, 300), '200-300', 1000, [2]),
            ('two windows, one pass', (250, 620), '600-700,200-300', 1000, [1, 1]), ('a recording that ends first', (), '200-300', 90, [1])):
        got = [sum(f.values()) for _, _, f, _ in judge(Engine(faults), None, '', parse(windows), 100, trace(frames))]
        if got != want:
            bad.append('windows, %s: %r, want %r' % (what, got, want))
    return bad


if __name__ == '__main__':
    if sys.argv[1:] == ['--selfcheck']:
        b = selfcheck()
        print('windows selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
        raise SystemExit(1 if b else 0)
    raise SystemExit(main())
