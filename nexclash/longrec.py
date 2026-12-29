"""Very long recordings (LONG frames and more; The Sentinel's holds 4.4 million, a day of play): cut into parts that run side by side, and
replayed by sample.

parts(rzx): the recording as PARTS files, each a recording of its own that starts from the machine's state at its first frame. One replay
makes them (about 12,000 frames a second); they are kept with the ROM check's replays (nextboot._cache_dir) under the content of the recording
and of the code, so the next check has them at once. nexclash/wholescan.py plays them side by side: the same answer as the whole.

sample(rzx, seed): what a full verification of such a recording replays instead of all of it: its first HEAD frames and SECTIONS sections of
SECTION frames, one at a random place in each of as many equal stretches. The seed is made of the recording's and the builds' MD5s: a run is
repeatable, a changed build gets other places, nobody picks them. Every section must pass, a fault in one is a fault of the build. What the build
leaves in the game's memory at the start is still looked for over the whole recording (nextboot.rom_paths). It is a
SAMPLE: words() says how much was played and how rare a fault must be to be missed. `selftest.py --game GAME --verify --recording` plays it all.
Not for a recording of several episodes (each its own start state): those are played whole.
"""
import hashlib
import json
import os
import random
import re
import shutil
import sys
import tempfile
from types import SimpleNamespace

LONG = 500_000                 # frames: from here on a recording is long (2.8 hours)
PARTS = 10
HEAD, SECTIONS, SECTION = 20_000, 24, 2_000
NAME = re.compile(r'_section_(\d+)\.rzx$')
WHOLE = '.whole'                # beside the section a recording begins with: the path of the recording it was taken from


def _load(path):
    """-> (the raw first snapshot block, its Snapshot, [(fetches, from, to)], the port values), every input block in one; None: several episodes."""
    from skoolkit.rzxplay import InputRecording, parse_rzx
    from skoolkit.snapshot import Snapshot
    from . import rzx
    blocks = parse_rzx(path)
    snaps = [b for b in blocks if isinstance(b.obj, Snapshot)]
    if not snaps or len(snaps) - 1 > rzx.autosave_snapshots(path) or not isinstance(blocks[0].obj, Snapshot):
        return None
    frames, data = [], bytearray()
    for b in blocks:
        if isinstance(b.obj, InputRecording):
            at = len(data)
            data += bytes(b.obj.data)
            frames += [(f.fetch_counter, f.start + at, f.end + at) for f in b.obj.frames]
    return snaps[0].data, snaps[0].obj, frames, data


def _file(out, snapshot, frames, data):
    """An RZX of a snapshot block and these frames."""
    import struct
    import zlib
    io = bytearray()
    for n, a, b in frames:
        io += struct.pack('<HH', n, b - a) + data[a:b]
    io = zlib.compress(bytes(io), 6)
    with open(out + '.tmp', 'wb') as f:
        f.write(b'RZX!' + struct.pack('<BBI', 0, 13, 0) + struct.pack('<BI', 0x10, 29) + b'longrec'.ljust(20, b'\0') + struct.pack('<HH', 1, 0))
        f.write(bytes(snapshot) + struct.pack('<BIIBII', 0x80, 18 + len(io), len(frames), 0, 0, 2) + io)
    os.replace(out + '.tmp', out)


def _state(ctx):
    """The machine as a snapshot block."""
    import struct
    import zlib
    from skoolkit.simutils import get_state
    s = ctx.snapshot
    ram, registers, state = get_state(ctx.simulator)[:3]
    s.set_ram(ram)
    s.set_registers_and_state(registers, state)
    d = bytes(s.data())
    z = zlib.compress(d, 6)
    return struct.pack('<BII', 0x30, 17 + len(z), 2) + s.type.lower().encode().ljust(4, b'\0') + struct.pack('<I', len(d)) + z


def cut(path, wanted):
    """wanted: [(first frame, frames, file)]. One replay up to the last of them. -> True, or None: it can not be cut (several episodes, a
    replay that loses the recording, a snapshot format that can not be written)."""
    import skoolkit.rzxplay as rp
    from skoolkit import SkoolKitError
    got = _load(path)
    if got is None or got[1].type == 'SNA':
        return None
    head, snap, frames, data = got
    ctx, at = rp.RZXContext(None), 0
    opts = SimpleNamespace(cmio=False, python=False, quiet=True, stop=len(frames) + 1, force=False)
    ctx.total_frames = len(frames)
    try:
        for start, n, out in sorted(wanted):
            if start > at:
                if at == 0:
                    rp.process_block(snap, opts, 0, ctx)
                step = SimpleNamespace(frames=[SimpleNamespace(fetch_counter=c, start=a, end=b) for c, a, b in frames[at:start]], data=data, tstates=0)
                rp.process_block(step, opts, 0, ctx)
                at = start
            _file(out, _state(ctx) if at else head, frames[start:start + n], data)
    except SkoolKitError:
        return None
    return True


def _key(path, *more):
    from . import nextboot
    with open(__file__, 'rb') as f:
        code = hashlib.md5(f.read()).hexdigest()
    return nextboot._cache_key(path, None, None, ['longrec', code] + list(more))


def _good(folder, names):
    """The files are there as they were written."""
    try:
        with open(os.path.join(folder, 'md5.json'), encoding='utf-8') as f:
            want = json.load(f)
        return sorted(want) == sorted(names) and all(_md5(os.path.join(folder, n)) == v for n, v in want.items())
    except (OSError, ValueError):
        return False


def _md5(path):
    with open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def frames_of(path):
    from .simrun import rzx_frames
    return rzx_frames(path)[0]


def parts(path, of=None, folder=None):
    """-> [(first frame, frames, file)] in order, or None when the recording can not be cut. folder: where to put them when no cache is kept."""
    from . import nextboot
    of = of or frames_of(path)
    step = -(-of // PARTS)
    todo = [(a, min(step, of - a)) for a in range(0, of, step)]
    keep, key = nextboot._cache_dir(), _key(path, PARTS)
    to = os.path.join(keep, 'parts_' + key) if keep and key else folder
    if to is None:
        return None
    out = [(a, n, os.path.join(to, 'part_section_%d.rzx' % a)) for a, n in todo]
    names = [os.path.basename(f) for *_, f in out]
    if _good(to, names):
        return out
    os.makedirs(os.path.dirname(to) or '.', exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='parts_tmp_', dir=os.path.dirname(to) or '.')
    try:
        if not cut(path, [(a, n, os.path.join(tmp, os.path.basename(f))) for a, n, f in out]):
            return None
        with open(os.path.join(tmp, 'md5.json'), 'w', encoding='utf-8') as f:
            json.dump({n: _md5(os.path.join(tmp, n)) for n in names}, f)
        if os.path.isdir(to) and not _good(to, names):
            shutil.rmtree(to, ignore_errors=True)
        try:
            os.replace(tmp, to)
        except OSError:                                 # another run was quicker
            pass
        return out if _good(to, names) else None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def side_by_side(f, rows):
    """[f(*row)] in order, in as many processes as NEXCLASH_WORKERS allows (else half the PC's, 8 at most); one after the other when that fails."""
    n = int(os.environ.get('NEXCLASH_WORKERS', 0)) or min(8, max(1, (os.cpu_count() or 2) // 2))
    if n > 1 and len(rows) > 1:
        try:
            import concurrent.futures
            with concurrent.futures.ProcessPoolExecutor(min(n, len(rows))) as pool:
                return list(pool.map(f, *zip(*rows)))
        except (OSError, RuntimeError, ImportError):
            pass
    return [f(*r) for r in rows]


def places(of, seed):
    """[first frame]: the start and one random place in each of SECTIONS equal stretches of the rest."""
    r = random.Random(seed)
    room = of - HEAD
    return [0] + [HEAD + room * k // SECTIONS + r.randrange(max(1, room // SECTIONS - SECTION)) for k in range(SECTIONS)]


def sample(path, seed, folder):
    """The sections as files in folder -> ([file], frames of the recording), or None: play it whole (not long, or it can not be cut)."""
    of = frames_of(path)
    if of < LONG:
        return None
    ps = parts(path, of, os.path.join(folder, 'longrec_parts'))
    if not ps:
        return None
    stem = os.path.splitext(os.path.basename(path))[0]
    jobs, files = {}, []
    for a in places(of, seed):
        first, n, src = next(p for p in ps if p[0] <= a < p[0] + p[1])
        want = min(HEAD if a == 0 else SECTION, first + n - a)
        out = os.path.join(folder, '%s_section_%d.rzx' % (stem, a))
        files.append((out, want))
        jobs.setdefault(src, []).append((a - first, want, out))
    if not all(side_by_side(cut, list(jobs.items()))):
        return None
    with open(files[0][0] + WHOLE, 'w', encoding='utf-8') as f:
        f.write(os.path.abspath(path))
    return files, of


def whole_of(path):
    """The recording whose start this section is, or None: any other recording, a section from its middle."""
    try:
        with open(path + WHOLE, encoding='utf-8') as f:
            return f.read()
    except OSError:
        return None


def choose(paths, builds, folder):
    """What a full verification replays: every recording as it is, a long one by sample. builds: the MD5s of the builds it verifies.
    -> (recordings, [words for each that was sampled], the stamp's word on the replay or None)"""
    out, notes, short = [], [], []
    for p in paths:
        seed = hashlib.md5(json.dumps([_md5(p)] + sorted(builds)).encode()).hexdigest()[:8]
        got = sample(p, seed, folder)
        if got is None:
            out.append(p)
            continue
        out += [f for f, _ in got[0]]
        notes.append('%s: %s' % (os.path.basename(p), words(*got, seed)))
        short.append('%d of %d frames of %s, seed %s' % (sum(n for _, n in got[0]), got[1], os.path.basename(p), seed))
    return out, notes, 'sample: ' + '; '.join(short) if short else None


def words(files, of, seed):
    n = sum(k for _, k in files)
    return 'a SAMPLE of its recording: the first %d frames and %d sections at random places (seed %s), %d of %d frames (%.1f %%). A fault in one ' \
        'stretch of eight or more would be met with 95 %% certainty, a rarer one may be missed; --recording plays it all' % (
            files[0][1], len(files) - 1, seed, n, of, 100 * n / of)


def selfcheck():
    """A made-up recording, small numbers: the parts and sections hold the machine as the whole replay has it, a kept part that was damaged is
    made anew, the places depend on the seed and cover every stretch, episodes are refused. -> [problems]"""
    from unittest import mock
    from skoolkit.snapshot import write_snapshot
    from . import rzx, wholescan as W
    me, bad = sys.modules[__name__], []
    want = lambda ok, why: ok or bad.append('longrec selfcheck: ' + why)            # noqa: E731
    code = [0xFB, 0x21, 0x00, 0x90, 0x34, 0xDB, 0xFE, 0x32, 0x01, 0x90, 0x7E, 0xFE, 0xC8, 0x20, 0x02, 0x36, 0x00, 0x18, 0xEE]     # EI: count in 0x9000, IN A,(254) to 0x9001
    with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, NEXCLASH_ROM_PATHS_CACHE=os.path.join(d, 'keep'), NEXCLASH_WORKERS='1'), \
            mock.patch.multiple(me, LONG=300, PARTS=4, HEAD=40, SECTIONS=5, SECTION=20):
        m = [0] * 0xC000
        m[0x4000:0x4000 + len(code)] = code
        z80 = os.path.join(d, 's.z80')
        write_snapshot(z80, m, ['PC=32768', 'SP=32700'], ['iff=1', 'im=1'])
        with open(z80, 'rb') as f:
            snap = f.read()
        from .machine import Machine
        r = Machine(z80)
        rows = [r.frame(frozenset(['SPACE'] if k // 7 % 2 else [])) for k in range(400)]
        one, two = os.path.join(d, 'one.rzx'), os.path.join(d, 'two.rzx')
        rzx.write_rzx(one, [(snap, rows)])
        rzx.write_rzx(two, [(snap, rows[:200]), (snap, rows[200:])])

        def states(p):
            out = []
            rzx._replay(p, lambda n, mem: out.append(bytes(mem[0x8F00:0x9010])))
            return out
        whole = states(one)
        ps = parts(one)
        want(ps and [p[0] for p in ps] == [0, 100, 200, 300] and sum((states(f) for *_, f in ps), []) == whole, 'the parts are not the recording')
        want(len(set(whole)) > 50, 'the made-up program stands still')
        with open(ps[1][2], 'ab') as f:
            f.write(b'x')
        want(parts(one) == ps and sum((states(f) for *_, f in ps), []) == whole, 'a damaged part was taken')
        with mock.patch.object(me, 'cut', side_effect=AssertionError):
            want(parts(one) == ps, 'kept parts were made again')
        want(parts(two) is None, 'a recording of two episodes was cut')
        files, of = sample(one, 'a', d)
        at = [int(NAME.search(f).group(1)) for f, _ in files]
        want(of == 400 and at[0] == 0 and [(a - 40) // 72 for a in at[1:]] == [0, 1, 2, 3, 4] and all(states(f) == whole[a:a + n] for (f, n), a in zip(files, at)),
             'the sections: %s' % at)
        want(places(400, 'a') == at != places(400, 'b'), 'the places do not follow the seed')
        want('of 400 frames' in words(files, of, 'a'), words(files, of, 'a'))
        want(whole_of(files[0][0]) == os.path.abspath(one) and whole_of(files[1][0]) is None, 'the first section does not name its recording')
        got = choose([two, one], ['x'], d)
        want(got[0][0] == two and len(got[0]) == 7 and len(got[1]) == 1 and (got[2] or '').startswith('sample: 140 of 400 frames of one.rzx, seed '), 'what is chosen: %s' % (got,))
        want(got[0] == choose([two, one], ['x'], d)[0] != choose([two, one], ['y'], d)[0], 'other builds get the same places')
        with mock.patch.object(me, 'LONG', 401):
            want(sample(one, 'a', d) is None and choose([one], ['x'], d) == ([one], [], None), 'a recording that is not long was sampled')
        # the scan over parts: the same answers as over the whole
        def ask(long, texts, vals=None):
            bs = W.spans(texts, False)
            for b in bs:
                b.values = vals and bytes([vals]) * len(b.cells)
            with mock.patch.object(me, 'LONG', 300 if long else 10**9), mock.patch.object(W, 'WINDOWS', () if long else W.WINDOWS):
                res = W.scan(one, bs, first=True)
            return [(b.state, b.frame) for b in bs], res['frames'], res['of'], res.get('parts')
        texts = ['0x9100-0x9103', '0x9000-0x9000', '0x9001-0x9001', '0x8000-0x8003']
        a, b = ask(False, texts), ask(True, texts)
        want(a[:3] == b[:3] and b[3] == 4 and a[0][0][0] == W.FREE and a[0][1][0] == W.USED and a[0][2][0] == W.WRITTEN, 'whole %s, in parts %s' % (a, b))
    return bad


if __name__ == '__main__':
    from nexclash import longrec                        # the module wholescan uses, not this copy
    problems = longrec.selfcheck()
    print('\n'.join(problems + ['longrec selfcheck: %s' % ('FAIL' if problems else 'PASS')]))
    sys.exit(bool(problems))
