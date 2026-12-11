"""Replay a long recording's verify in chunks side by side: the skeleton (each engine's verify stays its own).

    run(verify, patch, rzx_path, stop=None, collect=0, workers=None, warm=WARM, maxkeys=(), combine=None)
        -> (Counter, examples, states)

`verify(patch, rzx_path, stop=None, collect=0, start=0, warm=0)` is the engine's. It replays rzx_path from that
recording's own snapshot and runs every check, but counts and reports only from frame `warm` on. The frames before are
a lead-in that builds the patch's own state (owner planes, sprites, caches) from empty, the same in the hooks and in the
verifier's reading; a failure there belongs to the chunk before. `start` is the chunk's first frame in the whole
recording, for the frame numbers it reports. It returns (Counter, examples: {key: [items]}[, states: [(pc, ...)]]).

Merging: counters add up, except the keys in `maxkeys` (high-water marks such as 'most sprites on show'), which take
the largest. Example lists keep their first 4. An example key starting with '_' holds sums the engine merges itself:
`combine([those dicts, one a chunk])` -> examples to add (a pace from summed times, mean hook times). States keep the
first `collect` of each pc. Each chunk but the first is cut out of the recording with rzx.cut (the C simulator reaches
its first frame in seconds). NEXCLASH_WORKERS sets the processes (default: the cores less two, at most 24).

Worked example: La Abadia del Crimen's verify_parallel (2026-12-08): the whole 277,028-frame recording in 204 seconds
instead of 61 minutes, with the same frames, updates, copies, rows and sprite pixels as the serial run. Check a new
engine's chunked run once against its serial one on a few thousand frames.
"""
import os
from collections import Counter, defaultdict

WARM = 1500                             # not-address: frames of lead-in before a chunk counts (30 s of play)
_JOB = {}                               # the verify a forked worker runs (fork: the parent's function, no pickling);
#                                         where there is no fork it travels in the job (a module-level function)


def plan(total, workers, warm=WARM):
    """[(first frame, frames, lead-in)] covering 0..total once: the first chunk has no lead-in."""
    size = max(warm, -(-total // max(1, workers)))
    return [(s, min(size, total - s), min(warm, s)) for s in range(0, total, size)]


def _chunk(args):
    import shutil
    import tempfile
    from . import rzx as RZ
    patch, rzx_path, start, frames, lead, collect = args[:6]
    verify = args[6] if len(args) > 6 else _JOB['verify']
    if start == 0:
        got = verify(patch, rzx_path, stop=frames, collect=collect)
    elif start == lead:                 # its lead-in is the recording's start: no cut (rzx.cut starts at frame 1)
        got = verify(patch, rzx_path, stop=lead + frames, collect=collect, start=0, warm=lead)
    else:
        d = tempfile.mkdtemp(prefix='chunkverify-')
        try:
            cut = os.path.join(d, 'chunk.rzx')
            RZ.cut(str(rzx_path), start - lead, lead + frames, cut)
            got = verify(patch, cut, collect=collect, start=start - lead, warm=lead)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    return tuple(got) if collect else tuple(got) + ([],)


def merge(results, collect=0, maxkeys=(), combine=None):
    """[(Counter, examples, states)] -> one (Counter, examples, states), as `run` merges its chunks."""
    c, ex, states, raws = Counter(), defaultdict(list), [], []
    for cc, ee, ss in results:
        for k, v in cc.items():
            c[k] = max(c[k], v) if k in maxkeys else c[k] + v
        raw = {}
        for k, v in ee.items():
            if k.startswith('_'):
                raw[k] = v
            elif len(ex[k]) < 4:
                ex[k].extend(v[:4 - len(ex[k])])
        raws.append(raw)
        for x in ss:
            if sum(1 for y in states if y[0] == x[0]) < collect:
                states.append(x)
    if combine:
        for k, v in combine(raws).items():
            ex[k].extend(v)
    return c, dict(ex), states


def run(verify, patch, rzx_path, stop=None, collect=0, workers=None, warm=WARM, maxkeys=(), combine=None):
    """verify over the whole recording (or its first `stop` frames) in chunks side by side. -> (Counter, examples,
    states); the Counter has 'chunks'."""
    import multiprocessing as mp
    from . import rzx as RZ
    total = RZ.frame_count(str(rzx_path))
    if stop:
        total = min(total, stop)
    workers = workers or int(os.environ.get('NEXCLASH_WORKERS', 0)) or max(1, min(24, (os.cpu_count() or 2) - 2))
    jobs = [(patch, rzx_path, s, n, lead, collect) for s, n, lead in plan(total, workers, warm)]
    _JOB['verify'] = verify
    if 'fork' in mp.get_all_start_methods():
        method = 'fork'
    else:                               # no fork (Windows): spawned workers get the verify function pickled by name
        method = 'spawn'
        jobs = [j + (verify,) for j in jobs]
    with mp.get_context(method).Pool(min(workers, len(jobs))) as pool:
        got = list(pool.imap(_chunk, jobs))
    c, ex, states = merge(got, collect, maxkeys, combine)
    c['chunks'] = len(jobs)
    return c, ex, states


def selfcheck():
    """plan covers every frame once with at most WARM of lead-in; merge adds, keeps high-water marks, caps examples and
    states, and hands the '_' sums to combine. -> [problems]."""
    bad = []
    for total, workers in ((277028, 24), (2000, 24), (1, 4), (50000, 1)):
        p = plan(total, workers)
        if sum(n for _s, n, _l in p) != total or p[0][2] != 0 or any(s != q[0] + q[1] for (s, _n, _l), q in zip(p[1:], p)):
            bad.append('plan(%d, %d) does not cover the frames once' % (total, workers))
        if any(lead > WARM or lead > s for s, _n, lead in p):
            bad.append('plan(%d, %d): a lead-in longer than WARM or than the frames before it' % (total, workers))
    a = (Counter(frames=10, top=3, x=1), {'k': [1, 2, 3], '_sum': [{'t': 1}]}, [(1, 'a'), (2, 'b')])
    b = (Counter(frames=5, top=7, x=2), {'k': [4, 5], '_sum': [{'t': 2}]}, [(1, 'c')])
    c, ex, st = merge([a, b], collect=1, maxkeys=('top',),
                      combine=lambda raws: {'total': [sum(r['_sum'][0]['t'] for r in raws)]})
    if (c['frames'], c['top'], c['x']) != (15, 7, 3):
        bad.append('merge: counters %s' % dict(c))
    if ex.get('k') != [1, 2, 3, 4] or ex.get('total') != [3] or '_sum' in ex:
        bad.append('merge: examples %s' % ex)
    if st != [(1, 'a'), (2, 'b')]:
        bad.append('merge: states %s' % st)
    return bad


if __name__ == '__main__':
    print('chunkverify selfcheck:', selfcheck() or 'OK')
