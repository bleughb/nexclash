"""`python -m nexclash.moments ORIGINAL.z80 BUILD.nex MOMENTS.json [--recordings DIR] [--only NAME] [--out DIR] [--json F]` -
rare moments: play the original and the build from a moment a recording seldom shows (a bonus round, an advert, a death, a
game over, a second game), with several sets of keys, and compare the GAME, step by step. Shared plumbing, no game in it.

Why. A recording proves what it shows. International Karate 1.0 passed every check: its recording had bonus rounds, and the one hit
that mattered (on the fighter alone, never on the scenery) was noted as harmless. The round never ended for the player.

MOMENTS.json, one file a game: docs/profiles/<game>_moments.json, named in its record's "data":

  {"moments": [{"name": "bonus round", "what": "the flying thing's hit ends it",
                "from": {"rzx": "x.rzx", "frame": 5400},       (or {"keys": "SPACE 5, wait 100"} from the snapshot itself)
                "set": {"0x61C8": 3},                          (optional: bytes put in memory there, to get to the moment)
                "pc": "0x8000", "sp": "0xFF00",                (optional, with "set": where the game goes on)
                "keys": ["A 260", "wait 60, E 200", "random 7"],   (each one a run of its own)
                "frames": 260,
                "reach": "0x730C"}],                           (the ORIGINAL must run this address: the proof that the moment was there)
   "control": {"from": {"rzx": "x.rzx", "frame": 900}, "keys": "A 20, wait 180", "frames": 200},      (ordinary play, known good)
   "by_design": {"0x7903-0x90FF": "the picture buffer: the figures are sprites"}}      (a 128K bank: "7:0xC000-0xDAFF")

How. The original plays each set of keys and its port values are kept as a recording (written to --out, for any other check). The build
runs locked to it (hookdiff's lockstep) and the game memory of both is compared at each step. The build's bytes under `by_design` are
LEFT AS THEY ARE: the lockstep by itself puts the original's memory into the build at each step, the picture buffer with the figure in it
too, so the build's game would read a figure the player's machine does not have there, and a fault of exactly that kind stays hidden (measured: International Karate 1.0 agreed with the original under the plain
lockstep, and parts from it in 6 of 6 runs with the buffer left alone). All other memory is still made equal at each step.
- FAULT `parted`: the build's game went another way (the step where, what it was doing, what differs).
- FAULT `memory`: a byte differs that `by_design` does not name. The first run on a game lists the ranges to look at: name only
  what the build leaves out of a picture, or memory of the build's own; a variable of the game never belongs there.
- NOT COMPARABLE: the two part in the control, ordinary play, already: a build that draws or reads its keys in another rhythm than the
  original (smooth movement, more views a second). Steps of a frame cannot judge it; its engine's own verifier has to.
- NOT REACHED: the original never ran `reach` with these keys. Never a pass.
Not seen here: sprites left over (`python -m nexclash.standcheck ORIGINAL BUILD --rzx OUT/<moment>.rzx` takes the same recording), colours, pace.
STATE: run by hand, a WARNING, nothing calls it yet; the numbers are in games' own notes until the stages take it up."""
import argparse
import concurrent.futures
import json
import os
import random
import re
import sys
import tempfile

from . import hookdiff as hd
from . import windowcheck as wc

FRAMES, GAP, SHOWN, ENOUGH = 300, 32, 8, 0.5
WORDS = 4                       # words a by_design reason has at least


def number(x):
    return x if isinstance(x, int) else int(str(x), 0)


def spans(addrs, gap=GAP):
    """Addresses, a number or a 128K (bank, address) -> [(bank or None, first, last)], those up to `gap` apart together"""
    out = []
    for k, a in sorted(((None, x) if isinstance(x, int) else x for x in addrs), key=lambda x: (-1 if x[0] is None else x[0], x[1])):
        if out and out[-1][0] == k and a - out[-1][2] <= gap:
            out[-1][2] = a
        else:
            out.append([k, a, a])
    return [tuple(x) for x in out]


def text(addrs):
    s = ['%s0x%04X-0x%04X' % ('' if k is None else '%d:' % k, a, c) for k, a, c in spans(addrs)]
    return ', '.join(s[:SHOWN]) + (' and %d more' % (len(s) - SHOWN) if len(s) > SHOWN else '')


def load(data):
    """The file's object -> (moments, [(bank or None, first, last)] by design, problems)"""
    bad, ranges, seen = [], [], set()
    for k, why in (data.get('by_design') or {}).items():
        m = re.fullmatch(r'(?:([0-7]):)?0x([0-9A-Fa-f]{4})-0x([0-9A-Fa-f]{4})', k)
        lo, hi = (int(m[2], 16), int(m[3], 16)) if m else (0, 0)
        if not m or lo > hi or lo < (0xC000 if m[1] else hd.SCREEN_END):
            bad.append('by_design %s: wants "0xA-0xB" above the screen, or "BANK:0xC000-0xFFFF" for a 128K bank' % k)
        elif len(str(why).split()) < WORDS:
            bad.append('by_design %s: say what the build leaves out there, %d words or more' % (k, WORDS))
        else:
            ranges.append((int(m[1]) if m[1] else None, lo, hi))
    for m in data.get('moments') or []:
        name = m.get('name', '')
        if not re.fullmatch(r'[a-z0-9][a-z0-9 -]*', name) or name in seen:
            bad.append('moment %r: wants a name of its own in small letters, digits, spaces' % name)
        seen.add(name)
        bad += ['moment %s: no "%s"' % (name, k) for k in ('what', 'from', 'keys', 'reach') if not m.get(k)]
        if not isinstance(m.get('keys', []), list):
            bad.append('moment %s: "keys" is a list, one text a run' % name)
        if not set(m.get('from') or {}) in ({'rzx', 'frame'}, {'keys'}):
            bad.append('moment %s: "from" is {"rzx", "frame"} or {"keys"}' % name)
        if ('pc' in m or 'sp' in m) and not m.get('set'):
            bad.append('moment %s: "pc" and "sp" go with "set"' % name)
    c = data.get('control') or {}
    if not isinstance(c.get('keys'), str) or not set(c.get('from') or {}) in ({'rzx', 'frame'}, {'keys'}):
        bad.append('"control" wants {"from", "keys"}: a stretch of ordinary play, known good')
    if not data.get('moments'):
        bad.append('no moments')
    return data.get('moments') or [], ranges, bad


def steps(line, frames):
    """One run's keys -> [(held keys, frames)]; "random N": holds of any key by seed N"""
    from .machine import KEYPOS, parse_inputs
    from .recorder import parse_script
    m = re.fullmatch(r'random (\d+)(?: of (\S+))?', line.strip())
    if not m:
        return parse_script(line)
    rng, out, n = random.Random(int(m[1])), [], 0
    keys = m[2].split(',') if m[2] else sorted(KEYPOS)
    while n < frames:
        k = rng.randint(4, 40)
        out.append((parse_inputs(rng.choice(keys)) if rng.random() < 0.8 else frozenset(), k))
        n += k
    return out


class Stop(Exception):
    pass


def state_at(path, frame, out):
    """The machine at the end of `frame` of a recording, by the analysis player -> `out`, a .z80"""
    from . import simrun
    from skoolkit.simutils import get_state
    from skoolkit.snapshot import write_snapshot

    class Hook:
        sim = None

        def on_sim(self, sim):
            self.sim = sim

        def on_frame(self, n):
            if n >= frame:
                raise Stop
    h = Hook()
    try:
        simrun.play_rzx(path, h)
    except Stop:
        ram, regs, state, machine = get_state(h.sim)
        write_snapshot(out, ram, regs, state, machine)
        return out
    raise ValueError('%s ends before frame %d' % (os.path.basename(path), frame))


def begin(z80, m, folder, t):
    """A Machine standing at the moment"""
    from skoolkit import SkoolKitError
    from . import rzx
    from .machine import Machine
    at = m['from']
    if 'rzx' in at:
        part, z = os.path.join(t, 'from.rzx'), os.path.join(t, 'from.z80')
        path = os.path.join(folder, at['rzx'])
        try:
            rzx.cut(path, at['frame'], 1, part)
            z80 = rzx.extract_z80(part, z)
        except SkoolKitError:                            # a recording with snapshots on its way, which the plain replay cannot follow
            z80 = state_at(path, at['frame'], z)
    mac = Machine(z80)
    if 'keys' in at:
        for held, n in steps(at['keys'], 0):
            for _ in range(n):
                mac.frame(held)
    for a, v in (m.get('set') or {}).items():
        mac.sim.memory[number(a)] = number(v) & 255
    if 'pc' in m:
        mac.sim.registers[24] = number(m['pc'])
    if 'sp' in m:
        mac.sim.registers[12] = number(m['sp'])
    return mac


def record(mac, line, frames, out):
    """Play one run's keys from where the machine stands -> the recording `out`"""
    from .rzx import write_rzx
    first, rows = mac.z80_bytes(), []
    for held, n in steps(line, frames):
        for _ in range(min(n, frames - len(rows))):
            rows.append(mac.frame(held))
    while len(rows) < frames:
        rows.append(mac.frame(frozenset()))
    write_rzx(out, [(first, rows)])
    return out


def compare(b, own, path, by_design=(), reach=None):
    """One recording through both -> {'frames', 'reached', 'parted': [(frame, address, why, differing)], 'memory': {address: first frame}}"""
    from . import simrun
    boot, out = b.save(), {'frames': 0, 'reached': reach is None, 'parted': [], 'memory': {}, 'steps': 0}
    named = {a if k is None else (k, a) for k, lo, hi in by_design for a in range(lo, hi + 1)}
    skip = sorted(a for a in named if isinstance(a, int) and a not in own[0])
    banked = sorted(a for a in named if not isinstance(a, int) and a[1] not in own[1].get(a[0], ()))

    def page(k, a):
        """A 128K bank's byte: its 8K page in the build, and the place in it"""
        return b.st['pages'][2 * k + (a - 0xC000 >> 13)], a & 0x1FFF

    class Original(wc.Original):
        def before(self, pc):
            if pc == reach:
                out['reached'] = True
            return super().before(pc)

    def segment(start, log, run):
        (ram, o7), regs, scr = start
        b.restore(boot)
        wc._put_screen(b, scr, o7)
        run.sync(((ram, o7), regs), regs=True)
        real, k, info = run.sync, [0], {}
        out['steps'] += len(log)

        def sync(state, regs=False):
            """The lockstep's own, with the bytes by design left the build's"""
            e = log[min(k[0], len(log) - 1)]
            kept = [(a, b.peek(a)) for a in skip]
            also = [(x, page(*x)[0][page(*x)[1]]) for x in banked]
            new = [a for a in real(state, regs) if a not in named]
            for a, v in kept:
                b.poke(a, v)
            for x, v in also:
                pg, i = page(*x)
                pg[i] = v
            if regs:                                     # the build went another way: run_build counts it, and begins again from here
                out['parted'].append((e['frame'], e['pt'][0], info['lost'][-1][1], new))
            else:
                if not (out['parted'] and out['parted'][-1][0] == e['frame']):
                    for a in new:
                        out['memory'].setdefault(a, e['frame'])
                k[0] += 1
            return new
        run.sync = sync
        run.run_build(log, info=info)
    h = Original(lambda o: wc.Run(o, b, own, None), (), segment)
    out['frames'] = simrun.play_rzx(path, h, keep_snapshots='auto')
    h.finish()
    b.restore(boot)
    return out


def one(job):
    """One run in a process of its own -> its result"""
    z80, nex, folder, m, i, line, ranges, keep = job
    path, frames = os.path.join(keep, '%s_%d.rzx' % (m['name'].replace(' ', '_'), i + 1)), m.get('frames', FRAMES)
    r = {'moment': m['name'], 'keys': line, 'rzx': os.path.basename(path)}
    try:
        with tempfile.TemporaryDirectory() as t:
            record(begin(z80, m, folder, t), line, frames, path)
        o, b, _ = hd.start_sides(z80, nex)
        r.update(compare(b, hd.own_bytes(o, b), path, ranges, None if m['reach'] is None else number(m['reach'])))
    except Exception as e:                               # noqa: BLE001 - a run that cannot be played is said, never a pass
        return dict(r, verdict='NOT JUDGED', why='%s: %s' % (type(e).__name__, e))
    return dict(r, verdict=judged(r, frames))


def check(z80, nex, data, folder='.', only=None, out=None, say=None, jobs=1):
    """-> {'problems': [...], 'runs': [{'moment', 'keys', 'verdict', ...}]}; jobs: runs at the same time"""
    moments, ranges, bad = load(data)
    res = {'problems': bad, 'runs': []}
    if bad:
        return res
    with tempfile.TemporaryDirectory() as t:
        keep = out or t
        os.makedirs(keep, exist_ok=True)
        todo = [(z80, nex, folder, m, i, line, ranges, keep) for m in moments if not only or m['name'] == only for i, line in enumerate(m['keys'])]
        pool = concurrent.futures.ProcessPoolExecutor(min(jobs, len(todo) + 1)) if jobs > 1 else None
        try:
            control, parts = None, False
            for r in (pool.map if pool else map)(one, [(z80, nex, folder, dict(data['control'], name='control', reach=None), 0, data['control']['keys'], ranges, keep)] + todo):
                if control is None:
                    control = res['control'] = r
                    parts = bool(r.get('parted'))
                    if r['verdict'] != 'same' and say:
                        say(line_of(r))
                    continue
                if parts and r['verdict'] in ('FAULT', 'same'):
                    r['verdict'] = 'NOT COMPARABLE'
                res['runs'].append(r)
                if say:
                    say(line_of(r))
        finally:
            if pool:
                pool.shutdown()
    return res


def judged(r, frames):
    if r['parted'] or r['memory']:
        return 'FAULT'
    if r['frames'] < frames or r['steps'] < ENOUGH * frames:          # a hooked routine that runs on for whole frames hides them
        return 'NOT JUDGED'
    return 'same' if r['reached'] else 'NOT REACHED'


def line_of(r):
    s = '  %-14s %s, keys %s' % (r['verdict'], r['moment'], r['keys'])
    if 'why' in r:
        return s + ': ' + r['why']
    s += ': %d frames, %d steps' % (r['frames'], r['steps'])
    if r['verdict'] == 'NOT COMPARABLE':
        return s
    for f, pc, why, new in r['parted'][:3]:
        s += '\n    parted at frame %d, before 0x%04X: %s; differing: %s' % (f, pc, why, text(new) or 'no byte')
    if r['memory']:
        s += '\n    memory: %d byte(s) not by design, the first at frame %d: %s' % (len(r['memory']), min(r['memory'].values()), text(r['memory']))
    return s


def verdict(res):
    got = [r['verdict'] for r in res['runs']]
    if res['problems']:
        return 'PROBLEM'
    if 'FAULT' in got or res['control']['verdict'] == 'FAULT' and not res['control']['parted']:
        return 'FAULT'
    return 'same' if got and all(x == 'same' for x in got + [res['control']['verdict']]) else 'NOT JUDGED'


def summary(res):
    got = [r['verdict'] for r in res['runs']]
    return res['problems'] + ['Rare moments: %s: %d run(s), %s' % (verdict(res), len(got), ', '.join(
        '%s %d' % (k, got.count(k)) for k in ('same', 'FAULT', 'NOT COMPARABLE', 'NOT REACHED', 'NOT JUDGED') if k in got) or 'none')]


# ------------------------------------------------------------------ made-up game: a hit test that reads the picture
HIT, CNT, WHERE, BUF = 0x7000, 0x7001, 0x7002, 0x9000


def made_up_game():
    """Every frame: the buffer (32 bytes, 0x9000) is cleared, a figure's byte drawn into it at column 10 when O (or P) is held, a shot
    moves one column, the game reads the buffer at the shot, and the buffer is copied to the screen. Not 0 there: the hit counter goes up
    and the game runs 0x8100. -> 64K memory"""
    mem = [0] * 0x10000
    mem[0x5800:0x5B00] = [0x38] * 768
    w = lambda a: (a & 255, a >> 8)                                     # noqa: E731
    m = hd._Asm(mem)
    m.org(0x8000).emit(0xF3, 0x31, 0x00, 0xFF, 0xED, 0x56, 0xFB).label('loop').emit(
        0x76, 0x21, *w(BUF), 0x06, 32, 0xAF).label('clear').emit(0x77, 0x23, 0x10, ('rel', 'clear'), 0xCD, 'plot',
        0xCD, 'test', 0x21, *w(BUF), 0x11, 0x00, 0x48, 0x01, 0x20, 0x00, 0xED, 0xB0, 0x21, *w(CNT), 0x34, 0x18, ('rel', 'loop'))
    m.org(0x8080).label('plot').emit(0x3E, 0xDF, 0xDB, 0xFE, 0xE6, 0x03, 0xFE, 0x03, 0xC8, 0x3E, 0x7E, 0x32, *w(BUF + 10), 0xC9)
    m.org(0x80C0).label('test').emit(0x3A, *w(WHERE), 0x3C, 0xE6, 31, 0x32, *w(WHERE), 0x6F, 0x26, BUF >> 8, 0x7E, 0xA7, 0xC4, 'hit', 0xC9)
    m.org(0x8100).label('hit').emit(0x21, *w(HIT), 0x34, 0xC9)
    return m.done()


def made_up_build(mem, fault=False):
    """The figure is no longer drawn into the buffer (a CP in the store's place). The hit test asks a byte of the build's own instead, or,
    fault=True, still reads the buffer: no hit is ever found."""
    b = list(mem)
    at = bytes(b).index(bytes([0x32, (BUF + 10) & 255, BUF >> 8]), 0x8080)
    b[at:at + 3] = [0xCD, 0x00, 0xA0]                                   # CALL: note the figure, leave the buffer alone
    b[0xA000:0xA004] = [0x32, 0x40, 0xA0, 0xC9]
    b[0xA040] = 0
    if not fault:
        at = bytes(b).index(bytes([0x6F, 0x26, BUF >> 8, 0x7E, 0xA7]), 0x8000)
        b[at:at + 5] = [0xCD, 0x10, 0xA0, 0x00, 0xA7]
        b[0xA010:0xA024] = [0x6F, 0x26, BUF >> 8, 0xFE, 10, 0x7E, 0xC0, 0x3A, 0x40, 0xA0, 0xF5, 0xAF, 0x32, 0x40, 0xA0, 0xF1, 0xB6, 0xC9, 0, 0]
    return b


def selfcheck():
    """The made-up game: right build, faulty build, a byte not named, a moment not reached, the file's problems. -> failures"""
    from skoolkit.snapshot import write_snapshot
    from .machine import Machine
    bad, game = [], made_up_game()
    with tempfile.TemporaryDirectory() as t:                     # the ROM a snapshot is played with: its interrupt routine reads the keys
        z = os.path.join(t, 'g.z80')
        write_snapshot(z, game[0x4000:], ['pc=32768', 'sp=65280'], ['im=1', 'iff=0'])
        game[:0x4000] = list(Machine(z).sim.memory[:0x4000])
    buf = ((None, BUF, BUF + 31), (None, 0xA040, 0xA040))                # the picture buffer; the build's own note of the figure

    def run(fault, keys, ranges=buf, reach=0x8100):
        o, b = hd.flat_original(list(game)), hd.flat_build(made_up_build(game, fault))
        with tempfile.TemporaryDirectory() as t:
            z = os.path.join(t, 'g.z80')
            write_snapshot(z, game[0x4000:], ['pc=32768', 'sp=65280'], ['im=1', 'iff=0'])
            path = record(Machine(z), keys, 80, os.path.join(t, 'g.rzx'))
            r = compare(b, hd.own_bytes(o, b), path, ranges, reach)
        r['verdict'] = judged(r, 80)
        return r
    for what, args, want in (
            ('the right build', (False, 'O 80'), 'same'),
            ('the faulty build', (True, 'O 80'), 'FAULT'),
            ('the faulty build, a moment without a hit', (True, 'wait 80'), 'NOT REACHED'),
            ('the buffer not named', (False, 'O 80', ()), 'FAULT')):
        r = run(*args)
        if r['verdict'] != want:
            bad.append('moments: %s: %s, want %s: %s' % (what, r['verdict'], want, line_of(dict(r, moment='made up', keys=args[1]))))
        if what == 'the faulty build' and HIT not in r['memory'] and not r['parted']:
            bad.append('moments: the faulty build: the hit counter is not named: %s' % text(r['memory']))
    ok = {'control': {'from': {'keys': 'wait 1'}, 'keys': 'wait 9'}, 'moments': [{'name': 'end', 'what': 'x', 'from': {'keys': 'wait 1'}, 'keys': ['O 5'], 'reach': '0x8100'}]}
    one = ok['moments'][0]
    for words, data in (('', ok), ('no moments', {}), ('ordinary play', dict(ok, control=None)), ('no "reach"', {'moments': [{k: v for k, v in one.items() if k != 'reach'}]}),
                        ('say what', dict(ok, by_design={'0x9000-0x9010': 'buffer'})), ('above the screen', dict(ok, by_design={'0x4000-0x9010': 'the picture of the figures'})),
                        ('a name of its own', {'moments': [one, one]}), ('is a list', {'moments': [dict(one, keys='O 5')]})):
        got = '; '.join(load(data)[2])
        if (words not in got) or bool(words) != bool(got):
            bad.append('moments: the file, %s: %r' % (words or 'right', got))
    if steps('random 7', 100) != steps('random 7', 100) or steps('random 7', 100) == steps('random 8', 100):
        bad.append('moments: random keys do not follow their seed')
    return bad


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m nexclash.moments', description=__doc__.split('\n\n')[0])
    p.add_argument('z80', nargs='?')
    p.add_argument('nex', nargs='?')
    p.add_argument('moments', nargs='?')
    p.add_argument('--recordings', default='.', help='the folder of the recordings the moments come from')
    p.add_argument('--only', help='this moment alone')
    p.add_argument('--out', help='keep the made recordings here')
    p.add_argument('--json')
    p.add_argument('--jobs', type=int, default=3, help='runs at the same time (default 3)')
    p.add_argument('--selfcheck', action='store_true')
    a = p.parse_args(argv)
    if a.selfcheck:
        bad = selfcheck()
        print('\n'.join(bad) or 'moments: OK')
        return int(bool(bad))
    if not a.moments:
        p.error('give the original, the build and the moments file')
    with open(a.moments, encoding='utf-8') as f:
        data = json.load(f)
    res = check(a.z80, a.nex, data, a.recordings, a.only, a.out, say=lambda s: print(s, flush=True), jobs=a.jobs)
    print('\n'.join(summary(res)))
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f:
            json.dump(res, f, indent=1)
    return {'same': 0, 'FAULT': 1}.get(verdict(res), 2)


if __name__ == '__main__':
    sys.exit(main())
