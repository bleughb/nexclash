#!/usr/bin/env python3
"""Start + speed test: does a released build start, reach play and show its figures, and how fast does it run against the plain
conversion of the same snapshot? Run before every release (docs/BULK.md "Start + speed test"); needs the emulator (docs/CHECKS.md).

    python tools/speedtest.py GAME [GAME ...] | --all [--reference DIR] [--builds DIR] [--out DIR] [-j N] [--frames 1000] [--write]
    python tools/speedtest.py --pair PLAIN.nex SPRITES.nex --notes games/GAME.md [--out DIR] [--frames 1000]
                                                      two finished files of a game without a record, before its long replays
    python tools/speedtest.py --report [--out DIR]    the results so far, slowest first, then what was not reached
    python tools/speedtest.py --steps "FRAME:KEY/HELD ..." LAST ADDR[,ADDR] NEX [NEX ...] [--out DIR]
                                                      the step meter: the frame of every pass of the addresses in each file, keys
                                                      by frame up to frame LAST; against the first file it names WHERE time is lost
                                                      (pass numbers), also where --pair says `not measured`
    python tools/speedtest.py --selfcheck             made-up runs, no emulator and no game data

For each game (docs/records): the plain and the default build, taken from --builds by their MD5 or rebuilt from the reference
files by selftest.py. Both start in headless JNext (contended memory) and get the same keys: start keys by frame, then play keys
at the same game update (nexclash/pace.py). Inputs, the first that reaches play: the notes' `Pace start` / `Pace keys` / `Pace
pass`, a play profile in docs/profiles, the record's recording, generic keys. A run counts only when
  - both builds start and go on running the game's update (the pass address, found by itself where the notes name none),
  - the keys change the picture (against a run without them) and the build shows its figures (sprites, Layer 2, or the very
    picture of the plain build),
  - it is the same play: only the updates count up to where a figure stands elsewhere in the two pictures of one update (a game with
    a clock-driven random number drifts apart); up to 4 runs with other keys are added until --frames frames are together. A
    game whose every update takes the same number of frames in both runs is counted whole: its pace hangs on no figure.
Else the result is `not reached` or `not measured`, with the reason: no figure is guessed. A build that does not start is a
`fault`. Results go to OUT/results.jsonl by the build's MD5: a stopped run goes on where it was (--again measures anew).
--pair needs no record, no reference folder and no recording: the notes' keys only (`Pace start`, `Pace keys`, `Pace pass`; none: the pass
is found by itself), a few minutes. Exit 0: at least the minimum pace (0.96); 4: measured, below it: make the hooks faster before the
long replays; 1 and 2 as below. It is an early figure of this very file, not the check's.
A game that plays two different games (random numbers from R or a clock) and so is not measured: the notes' `- Pace constant:` line
(nexclash/pace.py) has copies of both files measured instead; the result says so. The real files must start, play and show their
figures all the same, and must not need more hook time an update than the copies.
--write puts the figure into the record field `speed` (nexclash/speedtag.py); then `python -m nexclash.records views`.
Exit 0: every game measured; 1: a fault; 2: something not reached or not measured. A slow game is no failure.
-j N runs N games at once, each with its own emulator; --lock FILE (once per worker) keeps the emulator lock of other work.
"""
import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [p for p in (ROOT, os.path.join(ROOT, 'tools')) if p not in sys.path]
from nexclash import boardmark, common, jnext as J, pace as P, speedtag  # noqa: E402

VERSION = 3                 # raise it when a figure's meaning changes: older results are measured again
FRAMES = 1000
SHOTS = 24                  # pictures of each run, spread over the updates
RECORDINGS = 3              # recordings of one game that are tried
SEEDS = 6                   # runs with other play keys, while the frames do not suffice
SAME = 0.5                  # share of the scene's cells that agree while two runs are in the same place
BURST = 0.1                 # share of the updates that follow another inside one game loop: more, and the address runs once per figure
NEAR = 0.7                  # share of the moving cells of each picture that have one of the other within a cell: the same moment of play
START_FRAMES = 1500         # a recording's keys up to here can still be a menu's
QUIET, GAP, HOLD = 300, 10, 8   # frames: profiles_of_recording()
OK, NOT_REACHED, NOT_MEASURED, FAULT = 'ok', 'not reached', 'not measured', 'fault'


def md5(path):
    return hashlib.md5(open(path, 'rb').read()).hexdigest()


# --- inputs ----------------------------------------------------------------------------------------------------------
def profiles_of_recording(text, length):
    """Play profiles from a recording's keys (nexclash.rzx.start_keys text over `length` frames), the shortest start first. What it
    pressed again and again late on is play; a start ends at another key (a menu's) that none follows for QUIET frames. A game reads its
    keys once an update: readings a few frames apart are one press, and a press is held at least HOLD frames."""
    from nexclash.simrun import parse_keys
    rows = []
    for a, b, ks in parse_keys(text):
        b, ks = b if b is not None else a, sorted(ks)
        if rows and rows[-1][2] == ks and a - rows[-1][1] <= GAP:
            rows[-1][1] = b
        else:
            rows.append([a, b, ks])
    late = {}
    for a, _, ks in rows:
        if a >= min(START_FRAMES, length // 2):
            for k in ks:
                late[k] = late.get(k, 0) + 1
    play = [k for k, n in sorted(late.items(), key=lambda kv: -kv[1]) if n >= 3][:6] or sorted({k for _, _, ks in rows for k in ks})[:6]
    menu = [(a, b) for a, b, ks in rows if a < START_FRAMES and not set(ks) <= set(play)]
    ends = [b for (a, b), after in zip(menu, menu[1:] + [(length + QUIET, 0)]) if after[0] - b >= QUIET] or [0]
    out = []
    for last in dict.fromkeys((ends[0], ends[-1])):
        start = [[max(0, a - 1), J.jnext_key(k), max(HOLD, b - a + 2)] for a, b, ks in rows if a <= last for k in ks]
        out.append({'start': start, 'play_from': max([f + d for f, _, d in start] or [0]) + 50, 'dirs': [J.jnext_key(k) for k in play]})
    return out


def notes_constant(text):
    import bulkmode
    return bulkmode.field(text, 'Pace constant')


def profiles(rec, ref, root=ROOT, text=None):
    """[(where from, a function that gives the JNext input profile)], in the order to try."""
    import bulkmode
    out, notes = [], os.path.join(root, 'games', rec.get('doc') or '-')
    if text is None:
        text = open(notes, encoding='utf-8').read() if os.path.isfile(notes) else ''
    start, keys, at = (bulkmode.field(text, 'Pace ' + k) for k in ('start', 'keys', 'pass'))
    if start or at:
        out.append(('the notes', lambda: bulkmode.emu_profile(start, keys or None, at)))
        if not keys:                                        # the notes' own default is Kempston: a game started with the keyboard ignores it
            out.append(('the notes, common play keys', lambda: dict({k: v for k, v in bulkmode.emu_profile(start, None, at).items() if k != 'first'},
                                                                    dirs=J.load_profile(None)['dirs'])))
    for f in sorted(glob.glob(os.path.join(root, 'docs', 'profiles', rec['name'] + '*.json'))):
        try:
            p = json.load(open(f, encoding='utf-8'))
        except ValueError:
            continue
        if isinstance(p, dict) and isinstance(p.get('start'), list) and 'play_from' in p:
            out.append((os.path.basename(f), lambda f=f: J.load_profile(f)))
    paths = [(r['name'], common.input_file(r.get('path') or '-', ref or '.')) for r in rec['inputs'].get('recordings') or []]
    paths = [(n, x) for n, x in paths if x.lower().endswith('.rzx') and os.path.isfile(x)]      # a record lists pictures and tapes there too
    for name, path in paths[:RECORDINGS]:                   # the reference folder, else $NEXCLASH_RECORDINGS
        kept = {}

        def read(k, path=path, kept=kept):
            if not kept:
                from nexclash import rzx
                kept.update(enumerate(profiles_of_recording(*rzx.start_keys(path, stop=3 * START_FRAMES))))
            return kept.get(k)
        out.append(('the recording ' + name, lambda read=read: read(0)))
        out.append(('the recording %s, a longer start' % name, lambda read=read: read(1)))
    return out + [('generic keys', lambda: J.load_profile(None))]


def builds(rec, ref, dirs, work, run=subprocess.run):
    """(the plain build or the snapshot, the default build), by the record's MD5s: from --builds, else rebuilt."""
    outs = rec['outputs']
    default = next(iter(boardmark.outputs_of(outs).values()))
    plain = (outs.get('plain') or {}).get('md5')

    def find(folders):
        got = {}
        for f in (f for d in folders for f in glob.glob(os.path.join(d, '**', '*.nex'), recursive=True)):
            got.setdefault(md5(f), f)
        return got
    w = os.path.join(work, 'rebuild')
    got = find(list(dirs) + [w])                           # w: what an earlier run rebuilt
    if default not in got or plain and plain not in got:
        if not ref:
            raise ValueError('no build with MD5 %s in --builds, and no reference folder to rebuild it from' % default[:8])
        p = run([sys.executable, os.path.join(ROOT, 'selftest.py'), ref, '--game', rec['name'], '--work', w], cwd=ROOT,
                capture_output=True, text=True)
        got.update({k: v for k, v in find([w]).items() if k not in got})
        if default not in got:
            why = [x for x in (p.stdout + p.stderr).splitlines() if x.startswith(('FAIL', 'selftest', 'SKIP', 'INCOMPLETE'))]
            raise ValueError('not rebuilt: %s' % (why or ['no build with MD5 %s' % default[:8]])[0][:200])
    snap = os.path.join(ref or '', rec['inputs']['snapshot'].get('path') or '-')
    orig = got.get(plain) or (snap if os.path.isfile(snap) else None)
    if os.path.isfile(snap):
        tape_original(rec, snap, got.get(plain))
    if not orig or md5(orig) == default:
        raise ValueError('nothing to compare with: ' + ('no plain build and no snapshot' if not orig else 'the default build is the plain one'))
    return orig, got[default]


def tape_original(rec, snap, plain, root=ROOT):
    """A record's comparison when the .z80 may wait for a tape: the notes' `- Pace original: plain:` line is held to what the
    .z80 does (bulkmode.pace_original()); without a plain build such a .z80 is no original. ValueError says which."""
    import bulkmode
    doc = os.path.join(root, 'games', rec.get('doc') or '-')
    text = open(doc, encoding='utf-8').read() if os.path.isfile(doc) else ''
    if bulkmode.field(text, 'Play state'):
        raise ValueError('not measured here: no key reaches play in reasonable time (the notes\' `Play state`): `runner.py precheck` measures it from inside play')
    start, at, line = (bulkmode.field(text, k) for k in ('Pace start', 'Pace pass', bulkmode.PACE_ORIGINAL))
    if line:
        why = bulkmode.pace_original(os.path.dirname(plain) if plain else '-', text, snap, start, at)[1] if plain else \
            '`- %s:` names a plain build and the record has none' % bulkmode.PACE_ORIGINAL
        if why:
            raise ValueError(why)
    elif not plain:
        hint = bulkmode.pace_original_hint(snap, start, at)
        if hint:
            raise ValueError('the record has no plain build%s' % hint)


# --- the runs --------------------------------------------------------------------------------------------------------
def shots(text, probe, at, jns=False):
    """P.script()'s text and a picture (and machine snapshot) at each of these updates."""
    return text + ''.join('on execute %d when u == %d do\n  screenshot "u%05d.png"\n%send\n' % (
        probe, u, u, '  save_snapshot "u%05d.jns"\n' % u if jns else '') for u in at)


def scene(path):
    """{cell: pattern} of the cells of a picture that hold more than one colour: which pixels are not the cell's commonest colour."""
    im = J.png_paper(path)
    px, out = im.load(), {}
    for cy in range(24):
        for cx in range(32):
            cell = [px[cx * 8 + x, cy * 8 + y] for y in range(8) for x in range(8)]
            top = max(sorted(set(cell)), key=cell.count)
            bits = tuple(c != top for c in cell)
            if any(bits):
                out[cx, cy] = bits
    return out


def agree(a, b):
    """The share of the cells with something in them that two scenes have in common (1.0 for two empty ones)."""
    every = set(a) | set(b)
    return sum(1 for c in every if a.get(c) == b.get(c)) / len(every) if every else 1.0


def bases(views):
    """{cell: its commonest pattern} over the pictures of one run: what does not move."""
    from collections import Counter
    return {c: Counter(v.get(c) for v in views).most_common(1)[0][0] for c in set().union(*views)} if views else {}


def moved(views):
    """The share of the picture's 768 cells that changed over the pictures of a run: a quiet screen says little of a scrolling one's pace."""
    return round(sum(len({v.get(c) for v in views}) > 1 for c in set().union(*views)) / 768, 3) if views else 0.0


def together(a, b, base_a, base_b):
    """How far two pictures of one update show the same moment (0-1): 0 in another place, else the smaller share of the moving cells of
    one that have a moving cell of the other within one cell (an outline or a mask adds a cell at most)."""
    if agree(a, b) < SAME:
        return 0.0
    ma, mb = [{c for c in set(v) | set(base) if v.get(c) != base.get(c)} for v, base in ((a, base_a), (b, base_b))]
    if len(ma) + len(mb) <= 4:                              # a counter's digit
        return 1.0
    near = lambda x, y: sum(1 for cx, cy in x if any((cx + i, cy + j) in y for i in (-1, 0, 1) for j in (-1, 0, 1))) / len(x) if x else 0.0
    return min(near(ma, mb), near(mb, ma))


def own_layer(path):
    """What a build draws over the ULA picture in a .jns snapshot: 'sprites', 'Layer 2' or None."""
    import zipfile
    f = J.Frame(path)
    if f.layer():
        return 'sprites'
    z = zipfile.ZipFile(path)
    l2 = json.loads(z.read('state/layer2.json'))
    at = l2.get('active_bank', 0) * 16384
    return 'Layer 2' if l2.get('enabled') and set(z.read('mem/ram.bin')[at:at + 49152]) - {0xE3} else None


def upto(run):
    """How many updates of a run count: up to the picture before the last one that agrees, when two in a row show another moment after it
    (a game that goes its own way is seen a picture late: what lies in between is no longer the same play); all of a game whose every update
    takes the same whole number of frames in both runs."""
    n = min(len(run['plain']), len(run['build']))
    frame = P.MHZ28 / 50
    took = [[round((b['C'] - a['C']) / frame) for a, b in zip(u[:n], u[1:n])] for u in (run['plain'], run['build'])]
    usual = max(set(took[0]), key=took[0].count) if took[0] else 0
    spent = [(u[n - 1]['C'] - u[0]['C']) / frame if n else 0 for u in (run['plain'], run['build'])]
    if usual and all(t.count(usual) >= 0.99 * len(t) for t in took) and abs(spent[0] - spent[1]) <= 1:
        return n
    good = before = 0
    for k, (i, s) in enumerate(run['same']):
        if s >= NEAR:
            before, good = good, i
        elif all(x < NEAR for _, x in run['same'][k:k + 2]):
            return min(n, before + 1)
    return n


def join(parts):
    """Update rows of several runs as one: each goes on at the clock where the last one ended."""
    out = []
    for rows in parts:
        d = {k: out[-1][k] - rows[0][k] for k in ('C', 'T28')} if out else {'C': 0, 'T28': 0}
        out += [dict(r, C=r['C'] + d['C'], T28=r['T28'] + d['T28']) for r in rows[1 if out else 0:]]
    return out


def bursts(rows):
    """(share, loops): the share of the updates that follow the one before within a third of a usual loop, and the loops there are when each
    such burst is one. An address run once per figure, not once per game loop, comes in bursts: its count hangs on how many figures there
    are, and a pace by it says nothing (The Sacred Armour of Antiriad: 0.96 by such an address, 0.82 by the loop)."""
    gaps = [b['C'] - a['C'] for a, b in zip(rows, rows[1:])]
    if len(gaps) < 20:
        return 0.0, len(rows)
    short = sum(g < 0.3 * sorted(gaps)[len(gaps) * 9 // 10] for g in gaps)
    return short / len(gaps), len(rows) - short


def odd(ws):
    """The indexes of the stretches (P.windows) in which the two runs did not do the same: the times differ by more than the build's hooks can
    cost, or win back at 28 MHz for 3.5, and one frame an update. The same event a stretch later in the other run leaves one such stretch and its
    opposite: as many of the stretches farthest off the middle the other way go with them. A slow scene stays: hooks explain it."""
    frame = P.MHZ28 / 50
    ratio = [w[2] / w[3] if w[3] else 0 for w in ws]
    mid = sorted(ratio)[len(ratio) // 2] if ratio else 1
    if not sum(w[4] for w in ws):                           # hooks that never leave 3.5 MHz: their time is not known
        return []
    slow = [i for i, w in enumerate(ws) if w[3] - w[2] > w[4] + frame * (w[1] - w[0])]
    fast = [i for i, w in enumerate(ws) if w[2] - w[3] > 7 * w[4] + frame * (w[1] - w[0])]
    far = lambda sign: sorted((i for i, r in enumerate(ratio) if sign * (r - mid) > 0.12), key=lambda i: -abs(ratio[i] - mid))
    return sorted(set(slow + fast + far(1)[:len(slow)] + far(-1)[:len(fast)]))


def judge(runs, frames=FRAMES):
    """The result of one input from what its runs gave -> {result, why, pace, worst, frames, updates}. A run: {started, plain, build
    (P.load()'s update rows from play on), idle (scene agreement of the plain run with the one without keys, per picture), same
    ([(update index, together())]), equal (pictures that are the plain build's own), figures ([what the build draws, per picture]), alive
    (the build's last pictures differ)}. Few updates alone are no stop: the address counted may be one the build runs less often."""
    import bulkmode
    no = lambda kind, why, **k: dict({'result': kind, 'why': why}, **k)
    parts = []
    for run in runs:
        if not run['started']:
            return no(FAULT, 'the build does not start')
        uo, ub = run['plain'], run['build']
        if len(uo) < 20:
            return no(NOT_REACHED, 'the plain build runs its update %d times after the start keys' % len(uo))
        if len(ub) < len(uo) // 4:
            few = 'the plain build runs %d updates, the default build %d: ' % (len(uo), len(ub))
            if run.get('alive'):
                return no(NOT_MEASURED, few + 'its picture goes on changing, so the address counted is no measure for this build')
            return no(FAULT, few + 'it stops or hangs')
        if run['idle'] and min(run['idle']) >= 0.999:
            return no(NOT_REACHED, 'the picture is the same with and without keys: the game does not read them there')
        drawn = max(sum(1 for x in run['figures'] if x), run['equal'])      # equal: figures on the ULA picture, as the original's
        if drawn * 2 < len(run['figures']) or not run['figures']:
            return no(NOT_REACHED, 'the build shows figures in %d of %d pictures' % (drawn, len(run['figures'])))
        k = upto(run)
        if k >= 2:
            parts.append((uo[:k], ub[:k]))
    uo, ub = join([a for a, _ in parts]), join([b for _, b in parts])
    n = round((uo[-1]['C'] - uo[0]['C']) / P.MHZ28 * 50) if uo else 0
    if n < frames:
        return no(NOT_MEASURED, 'the two runs show the same play for %d frames only (%d updates in %d run(s); %d frames are needed)' % (
            n, len(uo), len(runs), frames), frames=n, updates=len(uo))
    share, loops = bursts(uo)
    if share > BURST:
        return no(NOT_MEASURED, 'the address counted runs %d times in %d loops of the game, once per figure: no measure of its pace' % (
            len(uo), loops), frames=n, updates=len(uo), burst=round(share, 2))
    ws = P.windows(uo, ub, max(1, len(uo) // 30), len(uo))
    apart = odd(ws)
    if len(apart) > len(ws) // 5:
        return no(NOT_MEASURED, 'the two runs are not in the same game: %d of %d stretches differ by more than the hooks can cost' % (
            len(apart), len(ws)), frames=n, updates=len(uo))
    kept = [w for i, w in enumerate(ws) if i not in apart]
    res = dict(phases=P.phases(kept))
    drift = bulkmode.emu_drift(res)
    if drift:
        return no(NOT_MEASURED, 'the two runs are not in the same game: ' + '; '.join(drift.values()), frames=n, updates=len(uo))
    r = bulkmode.emu_phases(res)
    low = min((w for w in kept if w[3]), key=lambda w: w[2] / w[3])            # one stretch, where the means hide it
    return dict(result=OK, why='', pace=speedtag.cut(r['all']), worst=speedtag.cut(min(r['quiet'], r['busy'])), frames=n, updates=len(uo), runs=len(runs), apart=len(apart),
                slowest=[speedtag.cut(low[2] / low[3]), low[0], low[1] - 1])


def changing(nex, prof, probe, d, end, card):
    """Does the picture of a build that runs few updates still change at the end? Pictures by frame, not by update, of its last 400 frames."""
    shutil.rmtree(d, ignore_errors=True)
    at = [J.start_frame(nex) + end - 400 + 50 * k for k in range(8)]
    text = P.script(nex, prof, probe, 10 ** 6, 1, False, end) + ''.join('on scanline 0 once when FRAME >= %d do\n  screenshot "a%d.png"\nend\n' % (f, k) for k, f in enumerate(at))
    J.launch(nex, text, d, end, card).wait(timeout=900)
    seen = [scene(p) for p in sorted(glob.glob(os.path.join(d, 'a*.png')))]
    return sum(a != b for a, b in zip(seen, seen[1:])) >= 3


def hook_ms(runs):
    """Hook time an update of the build over all runs, the updates that do not count included."""
    rows = [r['build'] for r in runs if len(r['build']) > 1]
    n = sum(len(r) - 1 for r in rows)
    return round(sum(r[-1]['T28'] - r[0]['T28'] for r in rows) / P.MHZ28 * 1000 / n, 3) if n else 0.0


def attempt(orig, nex, prof, out, frames=FRAMES):
    """One input profile: find the update, run the plain build without play keys, then both with the same keys -> judge()'s result."""
    card = J.card()
    play, seed = prof.get('play_from', 0), 1
    probe, note = (J.num(prof['probe']), 'given') if prof.get('probe') else P.detect(orig, prof, card, None, out, seed, frames=play + START_FRAMES, build=nex)
    if probe is None:
        return {'result': NOT_REACHED, 'why': 'no game update found: ' + note}
    end = play + int(frames * 1.35) + 100
    off = {t: J.start_frame(p) for t, p in (('idle', orig), ('plain', orig), ('build', nex))}

    def go(tag, prog, p, at, jns=False, most=frames * 3):
        d = os.path.join(out, tag)
        shutil.rmtree(d, ignore_errors=True)
        J.launch(prog, shots(P.script(prog, p, probe, most, seed, False, end), probe, at, jns), d, end, card).wait(timeout=900)
        if not os.path.isfile(os.path.join(d, 'run.log')):
            return [], []
        rows, cnt = P.load(d)
        return P.undouble(rows)[0], cnt
    whole, prof = prof, {k: v for k, v in prof.items() if k not in ('start_orig', 'play_from_orig', 'probe_rearm', 'state', 'reach')}
    others = None
    while True:
        rows = go('idle', orig, dict({k: v for k, v in prof.items() if k not in ('first', 'tap')}, update_holds=[]), [])[0]
        first = next((r['u'] for r in rows if r['F'] - off['idle'] >= play), len(rows) + 1)      # the update at which play begins
        if note == 'given' or len(rows) - first + 1 >= 20 and bursts(rows[first - 1:])[0] <= BURST or others is None and len(rows) - first + 1 < 20:
            break
        others = P.other(orig, whole, card, None, out, seed, play + START_FRAMES)[:6] if others is None else others
        if not others:                                      # the address found runs once per figure, and none that runs once per loop also runs
            return {'result': NOT_MEASURED, 'why': 'no address found that runs once per game loop, with and without keys', 'probe': '0x%04X' % probe}
        probe = others.pop(0)
    n = max(20, len(rows) - first)
    at = [first + (k + 1) * n // (SHOTS + 1) for k in range(SHOTS)]
    most = len(rows) + n // 2 + 50                          # updates: more than the frames of a run hold
    pic = lambda tag, u, ext='png': os.path.join(out, tag, 'u%05d.%s' % (u, ext))
    take = lambda tag: {u: scene(pic(tag, u)) for u in at if os.path.isfile(pic(tag, u))}
    go('idle', orig, dict({k: v for k, v in prof.items() if k not in ('first', 'tap')}, update_holds=[]), at, most=most)
    idle, runs = take('idle'), []
    for seed in range(1, SEEDS + 1):
        keyed = dict(prof, update_holds=[[t + first, ks, h] for t, ks, h in J.schedule(prof, most, seed, unit='update')])
        uo, ub = go('plain', orig, keyed, at, most=most)[0], go('build', nex, keyed, at, True, most=most)[0]
        plain, build = take('plain'), take('build')
        bo, bb, both = bases(list(plain.values())), bases(list(build.values())), [u for u in at if u in plain and u in build]
        log = os.path.join(out, 'build', 'run.log')
        alive = len(ub) >= len(uo) // 4 or changing(nex, keyed, probe, os.path.join(out, 'alive'), end, card)
        runs.append({'alive': alive, 'started': bool(os.path.isfile(log) and (J.records(log, ('START',)) or ub)), 'plain': uo[first - 1:], 'build': ub[first - 1:],
                     'idle': [agree(idle[u], plain[u]) for u in at if u in idle and u in plain],
                     'same': [(u - first, together(plain[u], build[u], bo, bb)) for u in both], 'equal': sum(plain[u] == build[u] for u in both),
                     'moved': moved(list(plain.values())),
                     'figures': [own_layer(pic('build', u, 'jns')) for u in at if os.path.isfile(pic('build', u, 'jns'))]})
        J.contact([pic(t, u) for u in at[1::6] for t in ('plain', 'build')], os.path.join(out, 'look%d.png' % seed), cols=4)
        for f in glob.glob(os.path.join(out, 'build', '*.jns')):
            os.remove(f)
        got = judge(runs, frames)
        if got['result'] != NOT_MEASURED or got.get('burst'):  # an address that runs once per figure does so with other keys too
            break
    return dict(got, probe='0x%04X' % probe, hook_ms=hook_ms(runs), moved=max(r['moved'] for r in runs), same=[[round(s, 2) for _, s in r['same']] for r in runs])


PART = ('the two runs show the same play for', 'the two runs are not in the same game')     # judge()'s words for runs that part
HINT = (' (`- Pace state:` in the notes, bytes that tell the room or position, starts both counts at the game\'s own first step '
        'and stops them where the runs part)')


def with_constant(got, line, orig, nex, prof, work, frames, again=None):
    """attempt()'s result of the real files when their runs part and the notes name the read that makes them (`Pace constant`) -> the result of
    copies with that read made constant (key `copies`), or `got` with the reason added. Any other result of the real files stands."""
    if got['result'] != NOT_MEASURED or not got['why'].startswith(PART):
        return got
    no = lambda why: dict(got, why='%s; with a constant: %s' % (got['why'], why))
    try:
        o, b, words = P.constant_pair(orig, nex, P.constant_place(line), work)
    except ValueError as e:
        return no(str(e))
    new = (again or attempt)(o, b, prof, os.path.join(work, 'run'), frames)
    if new['result'] != OK:
        return no(new['why'])
    easier = P.copies_easier(got.get('hook_ms') or 0, new.get('hook_ms') or 0)
    return no(easier) if easier else dict(new, copies=words)


def first_profile(tries, orig, nex, work, frames, constant=''):
    """The inputs in their order until one is measured -> its result (key `keys`: where from), else the best there is with every reason."""
    tried, best = [], None
    for where, make in tries:
        try:
            prof = make()
            if prof is None:
                continue
            here = os.path.join(work, 'try%d' % len(tried))
            got = attempt(orig, nex, prof, here, frames)
            if constant and where.startswith('the notes'):
                got = with_constant(got, constant, orig, nex, prof, here + '_constant', frames)
        except Exception as e:                             # noqa: BLE001 - one input's trouble; the next may do, and the row says it
            got = {'result': NOT_MEASURED, 'why': '%s: %s' % (type(e).__name__, str(e)[:200])}
        got['keys'] = where
        tried.append('%s: %s' % (where, got['why'] or OK))
        if got['result'] == OK:
            return dict(got, why='')
        best = max([x for x in (best, got) if x], key=lambda x: (x['result'] == NOT_MEASURED, x.get('frames') or 0))
    parted = any(part in t for t in tried for part in PART)
    return dict(best, why=' | '.join(tried) + (HINT if parted else ''))


STEP_JUMPS = 8              # --steps: the passes where most frames are lost that are listed


def steps_script(keys, last, addrs, start=0):
    """The step meter's JNext script. keys: "FRAME:KEY/HELD ..." (frames held); ValueError on another form. start: the emulator's
    frame at which the file starts (frames given and reported count from there, as in the `Pace start` line)."""
    at = {}
    for e in keys.split():
        m = re.fullmatch(r'(\d+):([^/"]+)/(\d+)', e)
        if not m:
            raise ValueError('a key is FRAME:KEY/HELD, not %r' % e)
        at.setdefault(int(m[1]), []).append(J.down([m[2].upper()]))
        at.setdefault(int(m[1]) + int(m[3]), []).append(J.up([m[2].upper()]))
    at.setdefault(last, []).append('  exit 0\n')
    at = {f + start: v for f, v in at.items()}
    s = ''.join('on execute %d do\n  log "S%04X ${FRAME} ${CYCLE}"\nend\n' % (a, a) for a in addrs)
    return s + ''.join('on frame %d do\n%send\n' % (f, ''.join(at[f])) for f in sorted(at))


def steps_passes(log, start=0):
    """A step run's log -> {'ADDR': [[frame after start, cycle]]}."""
    got = {}
    for a, f, c in re.findall(r'S([0-9A-F]{4}) (\d+) (\d+)', log):
        if int(f) >= start:
            got.setdefault(a, []).append([int(f) - start, int(c)])
    return got


def steps_lines(runs, names, addrs):
    """runs: steps_passes() of each file -> (report lines, every file ran every address)."""
    out, ok = [], True
    for a in ('%04X' % x for x in addrs):
        base = runs[0].get(a, [])
        for n, (name, r) in enumerate(zip(names, runs)):
            v = r.get(a, [])
            if len(v) < 2:
                out.append('%s 0x%s: %d pass(es): nothing measured' % (name, a, len(v)))
                ok = False
                continue
            out.append('%s 0x%s: %d passes, frames %d-%d, %.3f frames a pass' % (name, a, len(v), v[0][0], v[-1][0],
                                                                                 (v[-1][0] - v[0][0]) / (len(v) - 1)))
            if not n or len(base) < 2:
                continue
            lag = [(v[i][0] - v[0][0]) - (base[i][0] - base[0][0]) for i in range(min(len(v), len(base)))]
            jumps = sorted(((lag[i] - lag[i - 1], i) for i in range(1, len(lag)) if lag[i] > lag[i - 1]), key=lambda x: (-x[0], x[1]))
            out.append('  against %s: %+d frames over %d passes%s' % (names[0], lag[-1], len(lag), ''.join(
                '; pass %d (frame %d) +%d' % (i, v[i][0], d) for d, i in jumps[:STEP_JUMPS])))
    return out, ok


def steps(keys, last, addrs, nexes, out):
    """--steps: run each file, keep OUT/steps.json, print the lines. Exit 0 measured, 2 not."""
    out = os.path.abspath(out)
    card, jobs = J.card(), []
    for i, x in enumerate(nexes):
        d = os.path.join(out, 't%d' % i)
        shutil.rmtree(d, ignore_errors=True)
        jobs.append((os.path.abspath(x), steps_script(keys, last, addrs, J.start_frame(x)), d, last, card, None))
    J.run_all(jobs, timeout=max(120, last // 10))
    runs = []
    for j in jobs:
        with open(os.path.join(j[2], 'run.log'), errors='replace') as f:
            log = f.read()
        said = re.search(r'SCRIPT ERROR (.*)', log)
        if said:                                    # a key the emulator does not know: nothing was measured
            print('speedtest --steps: the emulator refused the script: ' + said[1][:200])
            return 2
        runs.append(steps_passes(log, J.start_frame(j[0])))
    with open(os.path.join(out, 'steps.json'), 'w', encoding='utf-8') as f:
        json.dump(dict(zip((os.path.basename(x) for x in nexes), runs)), f)
    lines, ok = steps_lines(runs, [os.path.basename(x) for x in nexes], addrs)
    print('\n'.join(lines))
    return 0 if ok else 2


def bulkmode_field(text, key):
    import bulkmode
    return bulkmode.field(text, key)


def pair(plain, nex, notes, out, frames=FRAMES, in_play=False):
    """Two finished files and the game's notes -> the result row; no record, reference or recording. in_play: the files stand in play
    (`- Play state:`, nexclash/playstate.py): no start key is pressed."""
    name = os.path.splitext(os.path.basename(notes))[0]
    row = {'game': name, 'build': md5(nex), 'version': VERSION, 'asked': frames, 'against': os.path.basename(plain)}
    if md5(plain) == row['build']:
        return dict(row, result=NOT_MEASURED, why='both files are the same')
    text = open(notes, encoding='utf-8').read()
    if in_play:
        text = re.sub(r'(?mi)^\s*(?:[-*]\s*)?Pace start:.*$', '', text)
        if notes_constant(text):
            return dict(row, result=NOT_MEASURED, why='`Pace constant` changes the start\'s memory, which a `Play state` replaces')
    elif bulkmode_field(text, 'Play state'):
        return dict(row, result=NOT_MEASURED, why='play is reached from a `Play state` only: give the files of FOLDER/state with --in-play')
    tries = [t for t in profiles({'name': '-', 'inputs': {}}, None, text=text) if t[0].startswith('the notes')]
    if not tries:
        return dict(row, result=NOT_MEASURED, why='%s has no `Pace start` and no `Pace pass`' % os.path.basename(notes))
    work = os.path.join(os.path.abspath(out), name)
    os.makedirs(work, exist_ok=True)
    return dict(row, **first_profile(tries, plain, nex, work, frames, notes_constant(text)))


def pair_code(r):
    return {FAULT: 1, OK: 0 if (r.get('pace') or 0) >= common.PACE_MIN else 4}.get(r['result'], 2)


def one(name, a):
    """Every step for one game -> its result row."""
    rec = json.load(open(os.path.join(ROOT, 'docs', 'records', name + '.json'), encoding='utf-8'))
    work = os.path.join(os.path.abspath(a.out), name)
    os.makedirs(work, exist_ok=True)
    row = {'game': name, 'build': next(iter(boardmark.outputs_of(rec['outputs']).values()), None), 'version': VERSION, 'asked': a.frames}
    try:
        orig, nex = builds(rec, a.reference, a.builds or [], work)
    except (ValueError, OSError) as e:
        return dict(row, result=NOT_MEASURED, why=str(e)[:300])
    doc = os.path.join(ROOT, 'games', rec.get('doc') or '-')
    constant = notes_constant(open(doc, encoding='utf-8').read()) if os.path.isfile(doc) else ''
    return dict(row, against=os.path.basename(orig), **first_profile(profiles(rec, a.reference), orig, nex, work, a.frames, constant))


# --- the list --------------------------------------------------------------------------------------------------------
def results(out):
    """{(game, build MD5): the last row}, of this VERSION."""
    got = {}
    path = os.path.join(out, 'results.jsonl')
    for line in open(path, encoding='utf-8') if os.path.isfile(path) else ():
        try:
            r = json.loads(line)
        except ValueError:                                 # a line cut off when the run was stopped
            continue
        if r.get('version') == VERSION and not r.get('broken'):        # broken: the test itself stopped: asked again
            got[r['game'], r['build']] = r
    return got


def say(r):
    if r['result'] != OK:
        return '%-40s %s: %s' % (r['game'], r['result'].upper(), r['why'])
    return '%-40s %s (pace %.4f, worst third %.4f, %d updates in %d frames of play, %d %% of the picture moved, keys from %s)' % (
        r['game'], speedtag.say(r['pace']), r['pace'], r['worst'], r['updates'], r['frames'], round(100 * (r.get('moved') or 0)), r['keys']) + (
            '; from copies of both files, %s' % r['copies'] if r.get('copies') else '') + (
            '; slowest stretch %.4f (updates %d to %d)' % tuple(r['slowest']) if r.get('slowest') else '')


def write(r, when, root=ROOT):
    """The figure into the record's `speed` field; refused when the record holds another build by now."""
    import marks
    rec = marks.load(r['game'], root)
    was = speedtag.of(rec) or {}
    speedtag.put(rec, r['pace'], 'emulator (JNext), start + speed test against %s%s' % (
        r['against'], '; copies of both files, ' + r['copies'] if r.get('copies') else ''), when, worst=r['worst'], frames=r['frames'],
                 updates=r['updates'], build=r['build'], reason=was.get('reason') if r['pace'] < 1 else None)
    marks.save(rec, root)


def report(rows, out=print):
    key = {FAULT: 0, OK: 1, NOT_MEASURED: 2, NOT_REACHED: 3}
    for r in sorted(rows, key=lambda r: (key[r['result']], r.get('pace') or 0, r['game'])):
        out(say(r))
    n = lambda k: sum(1 for r in rows if r['result'] == k)
    out('speedtest: %d game(s): %d measured (%d below the original), %d not measured, %d not reached, %d fault(s)' % (
        len(rows), n(OK), sum(1 for r in rows if r['result'] == OK and r['pace'] < 1), n(NOT_MEASURED), n(NOT_REACHED), n(FAULT)))
    return 1 if n(FAULT) else 2 if n(NOT_REACHED) + n(NOT_MEASURED) else 0


def work_list(names, out, again, builds_now, measure, jobs=1, say_=print):
    """Measure what has no row yet, `jobs` at a time, each row written as soon as it is there -> the rows of names."""
    done, todo, lock = {} if again else results(out), [], threading.Lock()
    todo = [n for n in names if (n, builds_now[n]) not in done]
    if len(todo) < len(names):
        say_('speedtest: %d of %d done before, going on' % (len(names) - len(todo), len(names)))
    os.makedirs(out, exist_ok=True)
    queue = list(todo)

    def worker(k):
        while True:
            with lock:
                if not queue:
                    return
                n = queue.pop(0)
            r = measure(n, k)
            with lock:
                with open(os.path.join(out, 'results.jsonl'), 'a', encoding='utf-8') as f:
                    f.write(json.dumps(r) + '\n')
                done[r['game'], r['build']] = r
                say_('[%d left] %s' % (len(queue), say(r)))
    ts = [threading.Thread(target=worker, args=(k,)) for k in range(max(1, jobs))]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return [done[n, builds_now[n]] for n in names if (n, builds_now[n]) in done]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('games', nargs='*')
    ap.add_argument('--all', action='store_true', help='every record with a build')
    ap.add_argument('--reference', default=os.environ.get('NEXCLASH_REFERENCE'), help='the reference files (default $NEXCLASH_REFERENCE)')
    ap.add_argument('--builds', action='append', help='a folder of .nex files to take the builds from, by MD5 (repeatable)')
    ap.add_argument('--out', default='speedtest_out')
    ap.add_argument('-j', '--jobs', type=int, default=1)
    ap.add_argument('--lock', action='append', help='$NEXCLASH_JNEXT_LOCK of a worker, once per worker')
    ap.add_argument('--frames', type=int, default=FRAMES, help='frames of play that must be compared (at least %d)' % FRAMES)
    ap.add_argument('--write', action='store_true', help='write the figures into the records')
    ap.add_argument('--again', action='store_true')
    ap.add_argument('--report', action='store_true')
    ap.add_argument('--in-play', action='store_true', help='with --pair: the files stand in play already (a `Play state`): no start keys')
    ap.add_argument('--pair', nargs=2, metavar=('PLAIN', 'SPRITES'), help='two finished .nex files of a game without a record (with --notes)')
    ap.add_argument('--steps', nargs='+', metavar='ARG', help='KEYS LAST ADDR[,ADDR] NEX [NEX ...]: the step meter')
    ap.add_argument('--notes', help='the notes of the --pair game: its `Pace` lines')
    ap.add_argument('--one', help=argparse.SUPPRESS)
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        bad = selfcheck()
        print('speedtest selfcheck %s%s' % ('PASSED' if not bad else 'FAILED', ''.join('\n  ' + b for b in bad)))
        return 1 if bad else 0
    if a.one:                                              # a worker's child: one game, its row as the last line
        print('ROW ' + json.dumps(one(a.one, a)))
        return 0
    if a.steps:
        import bulkmode
        why = bulkmode.emu_missing() or ('wants KEYS LAST ADDR[,ADDR] NEX [NEX ...]' if len(a.steps) < 4 else
                                         ', '.join('no file ' + f for f in a.steps[3:] if not os.path.isfile(f)))
        if not why:
            try:
                return steps(a.steps[0], int(a.steps[1]), [int(x, 16) for x in a.steps[2].split(',')], a.steps[3:], a.out)
            except ValueError as e:
                why = str(e)
        print('speedtest --steps: ' + why)
        return 2
    if a.report:
        return report(list(results(a.out).values()))
    import bulkmode
    if a.pair or a.notes:
        why = 'wants PLAIN.nex SPRITES.nex and --notes' if not (a.pair and a.notes) else ', '.join(
            'no file ' + f for f in a.pair + [a.notes] if not os.path.isfile(f)) or bulkmode.emu_missing() or (
                '--frames is at least %d' % FRAMES if a.frames < FRAMES else '')
        if why:
            print('speedtest --pair: ' + why)
            return 2
        os.makedirs(a.out, exist_ok=True)
        r = pair(a.pair[0], a.pair[1], a.notes, a.out, a.frames, a.in_play)
        with open(os.path.join(a.out, 'pair.json'), 'w', encoding='utf-8') as f:
            json.dump(r, f, indent=1)
        print(say(r))
        code = pair_code(r)
        if code == 4:
            print('speedtest: below the minimum of %.2f: faster hooks before the long replays' % common.PACE_MIN)
        return code
    import marks
    recs = {r['name']: r for r in marks.all_records() if boardmark.outputs_of(r.get('outputs'))}
    names = sorted(recs) if a.all else a.games
    wrong = [n for n in names if n not in recs]
    if not names or wrong or a.frames < FRAMES or bulkmode.emu_missing():
        print('speedtest: ' + ('no record with a build: ' + ', '.join(wrong) if wrong else 'name the games, or --all' if not names else
                               '--frames is at least %d' % FRAMES if a.frames < FRAMES else bulkmode.emu_missing()))
        return 2
    now = {n: next(iter(boardmark.outputs_of(recs[n]['outputs']).values())) for n in names}

    def measure(n, k):
        env = dict(os.environ)
        if a.lock:
            env['NEXCLASH_JNEXT_LOCK'] = a.lock[k % len(a.lock)]
        cmd = [sys.executable, os.path.abspath(__file__), '--one', n, '--out', a.out, '--frames', str(a.frames)]
        cmd += ['--reference', a.reference] if a.reference else []
        for d in a.builds or []:
            cmd += ['--builds', d]
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=3600)
            row = [x for x in p.stdout.splitlines() if x.startswith('ROW ')]
            why = (p.stderr.strip().splitlines() or ['no result'])[-1]
        except subprocess.TimeoutExpired:
            row, why = [], 'over an hour'
        return json.loads(row[-1][4:]) if row else {'game': n, 'build': now[n], 'version': VERSION, 'result': NOT_MEASURED, 'why': why[:300], 'broken': True}
    rows = work_list(names, a.out, a.again, now, measure, a.jobs)
    if a.write:
        for r in rows:
            if r['result'] == OK:
                write(r, marks.today())
        print('speedtest: written into the records; then python -m nexclash.records views')
    return report(rows)


def selfcheck():
    """Made-up runs: a slow build is measured and passes, every way of not playing is said, a stopped list goes on."""
    import tempfile
    bad = []

    def want(ok, what):
        if not ok:
            bad.append(what)

    def rows(n, frames_each, slow=1.0, hang=None):
        c = int(P.MHZ28 / 50 * frames_each * slow)
        us = [dict(u=i + 1, F=int(500 + i * frames_each * slow), C=i * c, T28=i * c // 10, INT=0, AY=0, BP=0, DI=0) for i in range(n)]
        return us[:hang] if hang else us

    def run(times=1, **k):
        return [dict(dict(started=True, plain=rows(300, 4), build=rows(300, 4, 1.03), idle=[0.9, 0.7], equal=0,
                          same=[(20 * i, 0.9) for i in range(12)], figures=['sprites'] * 12), **k)] * times
    got = judge(run())
    want(got['result'] == OK and got['pace'] == 0.9708 and got['worst'] == 0.9708 and got['frames'] >= 1000, 'a build 3 %% slower: %s' % got)
    late = rows(300, 4)
    late = late[:200] + [dict(r, C=r['C'] + (i + 1) * 400000) for i, r in enumerate(late[200:])]
    got = judge(run(build=late))
    want(got['result'] == OK and got['worst'] < got['pace'] < 1, 'the worst third is no worse than the run: %s' % got)
    c = int(P.MHZ28 / 50)
    loop = lambda steps, n=600: [(sum(steps[:i % len(steps)]) + i // len(steps) * sum(steps)) * c for i in range(n)]
    beats = {0x9000: loop([0.5, 0.5, 2]), 0x9100: loop([3, 3, 3.4]), 0x9200: loop([1]), 0x9300: loop([0.02, 0.02, 3]), 0x9080: loop([3, 3, 3.4], 300)}
    want(P.steadiest(beats) == [0x9100, 0x9080], 'the address of the game loop was not taken: %s' % P.steadiest(beats))
    want(P.steadiest({0x9200: beats[0x9200]}) == [], 'an address that follows the interrupt was taken for the game loop')
    figures = [dict(r, C=(i // 3) * 4 * c + i % 3 * 20000) for i, r in enumerate(rows(900, 4))]
    got = judge(run(plain=figures, build=figures))
    want(got['result'] == NOT_MEASURED and '900 times in 300 loops' in got['why'], 'an address run once per figure measured the pace: %s' % got)

    def event(at, frames_more, slow=1.0):
        return [dict(r, C=r['C'] + (i > at) * frames_more * c) for i, r in enumerate(rows(300, 4, slow))]
    got = judge(run(plain=event(103, 90), build=event(143, 90, 1.03)))
    want(got['result'] == OK and got['pace'] == 0.9708 and got['apart'] == 2, 'one event at another moment of the two runs moved the pace: %s' % got)
    dear = [dict(r, C=r['C'] + max(0, min(i - 100, 40)) * 2 * c, T28=r['T28'] + max(0, min(i - 100, 40)) * 2 * c) for i, r in enumerate(rows(300, 4))]
    got = judge(run(build=dear))
    want(got['result'] == OK and got['apart'] == 0 and got['pace'] < 0.95, 'a scene the hooks slow down was left out: %s' % got)
    want(got['slowest'][0] < 0.7 < got['pace'] and 90 <= got['slowest'][1] <= 140 and 'slowest stretch' in say(dict(got, game='g', keys='k')),
         'the slowest stretch hid behind the mean: %s' % got)
    want(judge(run(build=rows(300, 4)))['pace'] == 1.0, 'the same pace is not 1')
    want(judge(run(figures=[None] * 12, equal=12))['result'] == OK, 'figures drawn on the ULA picture as the original\'s are no figures')
    for what, k, kind, word in (
            ('a build that never starts', dict(started=False), FAULT, 'does not start'),
            ('a build that hangs', dict(build=rows(300, 4, hang=30)), FAULT, 'stops or hangs'),
            ('few updates, but the picture goes on', dict(build=rows(300, 4, hang=30), alive=True), NOT_MEASURED, 'no measure for this build'),
            ('a menu that is never left', dict(plain=rows(3, 4)), NOT_REACHED, 'after the start keys'),
            ('keys the game does not read', dict(idle=[1.0, 1.0]), NOT_REACHED, 'with and without keys'),
            ('no figures', dict(figures=[None] * 9 + ['sprites'] * 3), NOT_REACHED, 'figures in 3 of 12'),
            ('another scene from update 40 on', dict(same=[(20 * i, 0.9 if i < 3 else 0.1) for i in range(12)]), NOT_MEASURED, 'same play for 80 '),
            ('too few frames', dict(plain=rows(200, 4), build=rows(200, 4)), NOT_MEASURED, '1000 frames are needed'),
            ('a pause in one run only', dict(build=rows(300, 4, 1.8)), NOT_MEASURED, 'not in the same game')):
        got = judge(run(**k))
        want(got['result'] == kind and word in got['why'] and 'pace' not in got, '%s: %s' % (what, got))
    want(judge(run(same=[(20 * i, 0.1 if i == 5 else 0.9) for i in range(12)]))['result'] == OK, 'one picture taken a frame apart ended the measurement')
    apart = [(20 * i, 0.9 if i < 7 else 0.1) for i in range(12)]          # alike up to update 120, surely together for 101: about 400 frames a run
    late = [dict(r, C=r['C'] + max(0, i - 105) * 100000) for i, r in enumerate(rows(300, 4))]
    got = judge(run(3, same=apart, build=late))
    want(judge(run(2, same=apart, build=late))['result'] == NOT_MEASURED and got['result'] == OK and got['pace'] == 1.0 and 1150 < got['frames'] < 1250,
         'the updates after the runs drifted apart were counted, or three runs did not add up: %s' % got)
    want(upto(run(same=[(0, 0.1)] * 12, build=rows(300, 4))[0]) == 300 and upto(run(same=[(0, 0.1)] * 12)[0]) == 1
         and upto(run(same=[(0, 0.1)] * 12, build=[dict(r, C=r['C'] + (i // 9) * 560000) for i, r in enumerate(rows(300, 4))])[0]) == 1, 'a frame-locked game')
    still = {(x, 20): 7 for x in range(30)}
    figure = lambda *cells: {**still, **{c: 9 for c in cells}}
    f1, f2, f3 = figure((3, 3), (3, 4), (4, 3)), figure((4, 3), (4, 4), (5, 3)), figure((9, 3), (9, 4), (10, 3))
    want(together(f1, f2, still, still) == 1 and together(f1, f3, still, still) == 0 and together(f1, {**f1, (9, 9): 9, (9, 10): 9, (8, 9): 9}, still, still) == 0.5
         and together(f1, {(1, 1): 4}, still, still) == 0 and bases([f1, f2, still, still]) == {**still, **{c: None for c in ((3, 3), (3, 4), (4, 4), (5, 3))}, (4, 3): bases([f1, f2, still, still])[4, 3]}, 'a figure somewhere else is the same play, or one a cell apart is not')
    want(moved([f1, f1]) == 0 and moved([f1, f2]) == round(4 / 768, 3), 'the share of the picture that moves')
    a, b = {(0, 0): 1, (1, 0): 2}, {(0, 0): 1, (1, 0): 3, (5, 5): 4}
    want(agree(a, a) == 1 and round(agree(a, b), 2) == 0.33 and agree({}, {}) == 1, 'the share of equal cells')
    p = profiles_of_recording('100-101:1; 105:1; 300-315:ENTER; 700-720:O; 900-910:SPACE; 1700-1710:O; 1800-1805:P; 1900-1902:O; 2000-2010:O; 2100:P; 2200:P', 4500)
    want(p == [{'start': [[99, '1', 8], [299, 'enter', 17]], 'play_from': 366, 'dirs': ['o', 'p']}, {'start': [[99, '1', 8], [299, 'enter', 17], [699, 'o', 22], [
        899, 'space', 12]], 'play_from': 961, 'dirs': ['o', 'p']}], 'a recording\'s start and play keys: %s' % p)
    with tempfile.TemporaryDirectory() as t:              # the notes' `Pace constant`, and two files without a record
        nexs = []
        for n, more in (('plain', b''), ('sprites', b'\xC9')):
            d = bytearray(512 + 3 * 0x4000)
            d[:4], d[18 + 5], d[18 + 2], d[18] = b'Next', 1, 1, 1
            d[512 + 0x4100:512 + 0x4102 + len(more)] = b'\xED\x5F' + more                  # LD A,R at 0x8100
            nexs.append(os.path.join(t, n + '.nex'))
            open(nexs[-1], 'wb').write(d)
        part = {'result': NOT_MEASURED, 'why': PART[0] + ' 80 frames only', 'hook_ms': 3.0}
        done, line = {'result': OK, 'why': '', 'pace': 0.9, 'worst': 0.9, 'frames': 1000, 'updates': 9, 'hook_ms': 3.0}, '0x8100: LD A,R: feeds the dice'
        asked = []

        def second(o, b, prof, out, frames, r=done):
            asked.append((o, b))
            return r
        take = lambda got, line=line, r=done: with_constant(dict(got), line, nexs[0], nexs[1], {}, os.path.join(t, 'c'), FRAMES,    # noqa: E731
                                                            lambda *x: second(*x, r=r))
        got = take(part)
        want(got['result'] == OK and got['pace'] == 0.9 and '0x8100' in got['copies'] and 'from copies' in say(dict(got, game='g', keys='k')), 'copies with a constant: %s' % got)
        want(asked and all(open(f, 'rb').read()[512 + 0x4100:512 + 0x4102] == bytes([0x3E, P.CONSTANT]) for f in asked[0]), 'the copies do not hold the constant')
        n = len(asked)
        for what, stays in (('a fault', dict(part, result=FAULT)), ('a real figure', done), ('no play', dict(part, result=NOT_REACHED)),
                            ('no figure for another reason', dict(part, why='the address counted runs 9 times'))):
            want(take(stays) == stays and len(asked) == n, 'copies were measured although the real files gave ' + what)
        for what, r in (('hides hook work', take(part, r=dict(done, hook_ms=1.0))), ('is no read', take(part, '0x8000: LD A,R: feeds the dice')), ('says nothing', take(part, '0x8100')),
                        ('parts too', take(part, r=part))):
            want(r['result'] == NOT_MEASURED and 'with a constant: ' in r['why'], 'a constant that %s was taken: %s' % (what, r))
        want([pair_code(x) for x in (done, dict(done, pace=0.96), dict(done, pace=0.9599), part, dict(part, result=NOT_REACHED), dict(part, result=FAULT))] == [4, 0, 4, 2, 2, 1],
             'the exit code of --pair')
        notes = os.path.join(t, 'new_game.md')
        open(notes, 'w').write('# x\n')
        r = pair(nexs[0], nexs[1], notes, t)
        want(r['game'] == 'new_game' and r['build'] == md5(nexs[1]) and 'no `Pace start`' in r['why'] and 'the same' in pair(nexs[0], nexs[0], notes, t)['why'],
             'two files without a record: %s' % r)
        real, seen_ = globals()['attempt'], []
        globals()['attempt'] = lambda o, b, prof, out, frames: seen_.append((o, b, prof)) or dict(done)
        try:
            open(notes, 'w').write('- Pace start: 5-9:SPACE\n- Pace keys: O, P\n- Pace pass: 0x8123\n- Pace constant: %s\n' % line)
            r = pair(nexs[0], nexs[1], notes, t)
        finally:
            globals()['attempt'] = real
        want(r['result'] == OK and seen_ and seen_[0][:2] == tuple(nexs) and seen_[0][2].get('probe') == '0x8123' and seen_[0][2]['dirs'] == ['o', 'p'], 'the notes of two files: %s' % r)
    with tempfile.TemporaryDirectory() as t:
        now = {g: g * 32 for g in 'abc'}
        calls = []

        def fake(n, k):
            calls.append(n)
            return {'game': n, 'build': now[n], 'version': VERSION, 'result': NOT_REACHED if n == 'b' else OK, 'why': 'x', 'pace': 0.9, 'worst': 0.9,
                    'updates': 9, 'frames': 1000, 'keys': 'k'}
        work_list(['a'], t, False, now, fake, 1, lambda *x: None)
        open(os.path.join(t, 'results.jsonl'), 'a').write('{"game": "b", "bui')         # stopped in the middle of a line
        open(os.path.join(t, 'results.jsonl'), 'a').write('\n')
        r = work_list(['a', 'b', 'c'], t, False, now, fake, 2, lambda *x: None)
        want(sorted(calls) == ['a', 'b', 'c'] and [x['game'] for x in r] == ['a', 'b', 'c'], 'a stopped list measured again or lost a game: %s' % calls)
        now['a'] = 'd' * 32
        work_list(['a'], t, False, now, fake, 1, lambda *x: None)
        want(calls.count('a') == 2, 'a new build kept the old build\'s figure')
        lines = []
        want(report(r, lines.append) == 2 and lines[-1] == 'speedtest: 3 game(s): 2 measured (2 below the original), 0 not measured, 1 not reached, 0 fault(s)'
             and report([r[0]], lines.append) == 0, 'the report: %s' % lines)
        os.makedirs(os.path.join(t, 'docs', 'records'))
        rec = {'name': 'a', 'outputs': {'sprites': {'file': 'a.nex', 'md5': 'd' * 32}}, 'mark': {'mark': 'beta'}}
        import marks
        marks.save(rec, t)
        write(dict(r[0], build='d' * 32, against='a.nex'), '2026-12-24', t)
        want((speedtag.of(marks.load('a', t)) or {}).get('pace') == 0.9 and not speedtag.problems(marks.load('a', t)), 'the figure is not in the record')
        try:
            write(dict(r[0], build='e' * 32, against='a.nex'), '2026-12-24', t)
            bad.append('the figure of another build was written')
        except ValueError:
            pass
    s = steps_script('10:SPACE/5', 100, [0x8000], 300)
    want('on frame 310 do' in s and 'on frame 400 do' in s and steps_passes('S8000 305 1\nS8000 12 1', 300) == {'8000': [[5, 1]]},
         'steps: frames are not counted from the file\'s start: %r' % s)
    s = steps_script('10:SPACE/5', 100, [0x8000])
    want('joystick 1 16' in steps_script('10:K:FIRE/5', 100, [0x8000]), 'steps: a joystick key')
    want('press "space"' in s and 'on frame 15 do' in s and 'on execute 32768 do' in s and 'exit 0' in s, 'steps script: %r' % s)
    try:
        steps_script('10:SPACE', 100, [0x8000])
        bad.append('steps: a key without its frames was taken')
    except ValueError:
        pass
    log = ''.join('x S8000 %d 7\n' % f for f in (10, 12, 14, 16, 18))
    slow = ''.join('x S8000 %d 7\n' % f for f in (10, 12, 17, 19, 21))       # planted: 3 frames lost at pass 2
    lines, ok = steps_lines([steps_passes(log), steps_passes(slow)], ['a', 'b'], [0x8000])
    want(ok and '  against a: +3 frames over 5 passes; pass 2 (frame 17) +3' in lines, 'steps did not name the lost pass: %s' % lines)
    want(not steps_lines([steps_passes(log), {}], ['a', 'b'], [0x8000])[1], 'steps: a file that never ran the address passed')
    return bad


if __name__ == '__main__':
    sys.exit(main())
