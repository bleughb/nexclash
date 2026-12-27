"""The NXC option "No busy-scene slowdown": busy scenes at the game's usual speed. OFF by default. GPL-3.0-or-later.

Many originals slow down when much is on the screen, and the default build keeps that (patch.pace-limiter): the slowdown
can be part of the play. With this option the drawing's saved time is not waited out piece by piece but kept until the loop's
end, and given back only up to the usual pass (asm/lib/hlib_steady.asm). Only where the time is spent changes: the game's
code, state, random numbers and R are the original's. When a game suits, and how it is measured: docs/techniques/
patch.steady-busy-scenes.md.

An engine offers it with (nexclash/buildcore.py calls option() after the build):

    STEADY_PASS = {'lines': 677}                                 the usual pass, lines (HLIB_STEADY_LINES of its asm)
    def steady_build(a, z80, name, out, src, dst):          write OUT/dst, the option's twin of the build OUT/src: same
        ...                                                 length, same content but the hooks. -> [problem]

and the line FEATURE in its notes (games/SLUG.md), which nexclash/newfeat.py carries into the NXC text.

    python -m nexclash.steady target RUN.log [T_LINE]       the usual pass: the median of the original's passes in play, from a
                                                            pace run (OUT/original/run.log; T a line: 224, 128K 228)
    python -m nexclash.steady scan DIR [T_LINE]             the games under DIR with stored speed runs (.../GAME/tryN/plain/
                                                            run.log): how much each slows down, and whether it suits
"""
import json
import os
import re
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MENU = 'No busy-scene slowdown'
FEATURE = 'NXC option: no slowdown in busy scenes, which gets harder'
WHAT = ('busy scenes keep the usual speed: the original slows down there and gives more time, so they are harder with this '
        'on. Off: as the original')
SLOW = 1.10                     # a game slows down when its busy passes (90th of 100) take this times the usual one
LOCKED = 0.80                   # share of passes on whole frames: the loop waits for the interrupt
FEW = 200                       # passes: fewer say nothing
U = re.compile(r'\] U u=(\d+) F=\d+ C=(\d+)')
FRAME = 69888


# ---- the option of a build

def toggle(without, loading=None, colours=None):
    """The NAME_outputs.json "toggles" entry. "logic": the player is told what it changes when it is switched on."""
    return {MENU: {'logic': True, 'what': WHAT, 'default': without, 'loading': loading, 'colours': colours or {}}}


def problems(mod, notes):
    """What is wrong with an engine's declaration -> [message] (none declared: [])."""
    from nexclash import newfeat
    d = getattr(mod, 'STEADY_PASS', None)
    if d is None:
        return []
    bad = []
    if not isinstance(d, dict) or not isinstance(d.get('lines'), int) or not 100 <= d['lines'] < 4000:
        bad.append('STEADY_PASS needs "lines", the usual pass in lines (python -m nexclash.steady target)')
    if not callable(getattr(mod, 'steady_build', None)):
        bad.append('STEADY_PASS without steady_build()')
    if FEATURE not in newfeat.features(notes):
        bad.append('the notes need the line "- New feature: %s"' % FEATURE)
    return bad


def option(mod, a, z80, out, name, say=print):
    """NAME_steady.nex (and its loading and colour twins) by the engine's steady_build + the entry in NAME_outputs.json.
    -> the menu name, None when the engine does not offer it. ValueError: a twin that is none."""
    if getattr(mod, 'STEADY_PASS', None) is None:
        return None
    from nexclash import nxc
    out = str(out)
    decl = os.path.join(out, name + '_outputs.json')
    have = lambda f: f if os.path.exists(os.path.join(out, f)) else None        # noqa: E731
    d = json.load(open(decl)) if os.path.exists(decl) else {
        'default': have(name + '_sprites.nex'), 'loading': have(name + '_sprites_loading.nex'), 'plain': have(name + '.nex')}
    if not d.get('default') or MENU in d.get('toggles', {}):
        return None
    if len(d.get('toggles', {})) >= nxc.TOGGLES_MAX:
        say('Steady    : not offered: the build already has %d options, the most a .nxc takes' % nxc.TOGGLES_MAX)
        return None

    def twin(f):
        if not f:
            return None
        g = f[:-4].replace('_sprites', '', 1) + '_steady.nex'
        bad = mod.steady_build(a, z80, name, out, f, g)
        if bad:
            raise ValueError('%s: %s' % (g, bad))
        x, y = (open(os.path.join(out, n), 'rb').read() for n in (f, g))
        if len(x) != len(y) or x == y:
            raise ValueError('%s: %s' % (g, 'the default build, byte for byte' if x == y else 'another length than %s' % f))
        return g
    sets = {k: {v: twin(c.get(v)) for v in ('default', 'loading')} for k, c in (d.get('colours') or {}).items()}
    entry = toggle(twin(d['default']), twin(d.get('loading')), sets)
    d.setdefault('toggles', {}).update(entry)
    with open(decl, 'w') as f:
        json.dump(d, f, indent=1)
    say('Steady    : NXC option "%s", off by default (%s)' % (MENU, entry[MENU]['default']))
    return MENU


# ---- which games: from the original's pass times

def passes(text):
    """The pass times of a pace run's log, in T of 3.5 MHz."""
    u = dict((int(a), int(c)) for a, c in U.findall(text))
    return [((u[k + 1] - u[k]) % (1 << 32)) / 8 for k in sorted(u) if k + 1 in u]


def figures(t, frame=FRAME):
    """-> usual pass (T), busy pass (90th of 100) / usual, share of passes that take whole frames, passes."""
    s = sorted(t)
    usual = statistics.median(s)
    near = [abs(x / frame - round(x / frame)) < 0.02 and x > frame / 2 for x in s]
    return usual, s[min(len(s) - 1, len(s) * 9 // 10)] / usual, sum(near) / len(s), len(s)


def suits(t, windows=True, frame=FRAME):
    """-> (does the option suit, why). windows: the engine waits with the current hlib_pace.asm. What no log shows, a person
    checks (the card): sound or music timed by the loop keeps its waits, beam-timed drawing rules the game out."""
    if len(t) < FEW:
        return False, 'only %d passes measured' % len(t)
    usual, busy, locked, _n = figures(t, frame)
    if locked >= LOCKED:
        return False, 'tied to the interrupt: %d%% of its passes take whole frames' % (100 * locked)
    if busy < SLOW:
        return False, 'no slowdown: a busy pass is %.2f of the usual one' % busy
    if not windows:
        return False, 'slows down (%.2f), but its hooks do not wait with the current asm/lib/hlib_pace.asm' % busy
    return True, 'a busy pass is %.2f of the usual one' % busy


def has_windows(slug, root=ROOT):
    """The engine's asm waits with the current pace library's windows."""
    p = os.path.join(root, 'asm', slug + '_hooks.asm')
    if not os.path.exists(p):
        return False
    s = re.sub(r';.*', '', open(p, encoding='utf-8').read())
    return 'hlib_pace.asm' in s and 'HLIB_PACE_V1' not in s and 'hlib_pace_wait' in s


def scan(top):
    """[(game, busy / usual, suits, why)], the slowest first: every game's longest stored run of the original."""
    best = {}
    for d, _dirs, files in os.walk(top):
        if 'run.log' in files and os.path.basename(d) == 'plain':
            slug = os.path.basename(os.path.dirname(os.path.dirname(d)))
            with open(os.path.join(d, 'run.log'), encoding='utf-8', errors='replace') as f:
                t = passes(f.read())
            if len(t) > len(best.get(slug, ())):
                best[slug] = t
    rows = [(g, figures(t)[1] if len(t) > 1 else 0.0) + suits(t, has_windows(g)) for g, t in best.items()]
    return sorted(rows, key=lambda r: (not r[2], -r[1]))


# ---- self-check

NEGATIVES = {           # planted fault -> (defines, (label, offset, bytes)...)
    'the windows still wait': (('NEG_WINDOWS_WAIT',), ()),
    'the bank is never given back': ((), (('hlib_steady_pay', 0, b'\xC9'),)),
    'all of the bank is given back': ((), (('hlib_steady_pass.room', 6, b'\x18'),)),
    'the debt is not taken off': ((), (('hlib_steady_net', 3, b'\x11\x00\x00\x00'),)),
}


def _library(neg=None):
    """Passes of known work on hlib_steady.asm -> [problem]. A pass is a list of (game lines, hook lines, target lines), target
    None: a debt hook. The original takes the game's lines + the targets; the option must take that when it is at most the
    usual pass, else the work itself, at least the usual pass."""
    from nexclash import hooklib as hl
    defines, patches = NEGATIVES[neg] if neg else ((), ())
    code, syms = hl.assemble(os.path.join(ROOT, 'asm', 'lib', 'hlib_steady_selftest.asm'), defines)
    code = bytearray(code)
    for label, off, new in patches:
        at = syms[label] + off - 0x8000
        code[at:at + len(new)] = new
    bad = []
    usual = syms['HLIB_STEADY_LINES']
    quiet = [(60, 5, 40)] * 5                                       # 500 lines
    owed = [(60, 5, 40)] * 5 + [(20, 20, None)]                     # 520, the debt hook's 20 paid from the bank
    even = [(100, 10, 40)] * 5                                      # 700: the usual pass itself
    busy = [(60, 10, 60)] * 9                                       # 1080, the work 630
    heavy = [(100, 20, 50)] * 9                                     # 1350, the work 1080: over the usual pass
    menu = [(300, 0, 5)] * 12                                       # 3660: no pass of the game, nothing owed after it
    for start in (0, 117, 290):
        sim, nm = hl._machine(bytes(code), 3, 8.0)
        nm.real = float(start * nm.t_line)

        def run(entry, **regs):
            hl.call(sim, syms[entry], {getattr(hl, k): v for k, v in regs.items()})

        def end():
            if 'hlib_steady_pass' in syms:
                run('hlib_steady_pass', H=0, L=0)

        def one(work):
            t0 = nm.now()
            for game, hook, target in work:
                nm.real += game * nm.t_line
                run('hlib_debt_open' if target is None else 'hlib_pace_open')
                nm.real += hook * nm.t_line
                if target is None:
                    run('hlib_debt_close', A=0)
                else:
                    run('hlib_pace_wait', A=0, H=target * 16 >> 8, L=target * 16 & 255)
            end()
            return (nm.now() - t0) / nm.t_line
        end()
        for what, work in (('quiet', quiet), ('a debt', owed), ('usual', even), ('busy', busy), ('quiet after busy', quiet),
                           ('over the usual pass', heavy), ('usual after it', even)):
            orig = sum(g + (h if t is None else t) for g, h, t in work) - sum(h for g, h, t in work if t is None)
            least = sum(g + h + 1.5 for g, h, _t in work)               # 1.5: the library's own time a hook, at 28 MHz
            want = orig if orig <= usual else max(usual, least)
            got = one(work)
            if abs(got - want) > 4:
                bad.append('%s pass from line %d: %.1f lines, want %d' % (what, start, got, want))
        one(menu)
        got = one(quiet)
        if 'hlib_steady_pass' in syms and got > 500 + 4:
            bad.append('the pass after a menu: %.1f lines, want at most 500' % got)
        if 'hlib_steady_stop' in syms:
            one(quiet)
            t0 = nm.now()
            for _ in range(3):
                nm.real += 60 * nm.t_line
                run('hlib_pace_open')
                run('hlib_pace_wait', A=0, H=640 >> 8, L=640 & 255)
            run('hlib_steady_stop')
            got = (nm.now() - t0) / nm.t_line
            if abs(got - 300) > 4:
                bad.append('the loop left: %.1f lines, want 300' % got)
    return bad


def declared(root=ROOT):
    """The engine modules with a STEADY_PASS declaration."""
    d = os.path.join(root, 'nexclash')
    return sorted(f[:-3] for f in os.listdir(d) if f.endswith('.py') and f != 'steady.py'
                  and re.search(r'^STEADY_PASS\s*=', open(os.path.join(d, f), encoding='utf-8').read(), re.M))


def selfcheck():
    """-> [(name, [problem])]: the library on known passes, each planted fault caught, the option on made-up builds, the rule on
    made-up passes, the engines that declare it."""
    import importlib
    import tempfile
    from types import SimpleNamespace
    from nexclash import newfeat, nxc
    out = [('steady: a pass keeps the original\'s time up to the usual pass, a busy one ends at the usual speed', _library())]
    for neg in NEGATIVES:
        out.append(('steady negative control: %s' % neg, [] if _library(neg) else ['%s not caught' % neg]))
    bad = [x for x in newfeat.problems([FEATURE])]
    if len(MENU) > 25 or len(WHAT.encode('ascii')) != len(WHAT):
        bad.append('the menu name or its text does not fit')
    with tempfile.TemporaryDirectory() as tmp:
        put = lambda f, b: open(os.path.join(tmp, f), 'wb').write(b)            # noqa: E731
        for f in ('g_sprites.nex', 'g_sprites_loading.nex'):
            put(f, f.encode())
        build = lambda new: SimpleNamespace(STEADY_PASS={'lines': 700}, steady_build=lambda a, z, n, o, src, dst: (  # noqa: E731
            put(dst, new(open(os.path.join(o, src), 'rb').read())), [])[1])
        silent = lambda *_: None                                                # noqa: E731
        for new, word in ((lambda b: b, 'byte for byte'), (lambda b: b + b'x', 'another length')):
            try:
                option(build(new), None, None, tmp, 'g', silent)
                bad.append('a twin that is %s passed' % word)
            except ValueError as e:
                if word not in str(e):
                    bad.append('wrong refusal: %s' % e)
        good = build(lambda b: b[::-1])
        if option(SimpleNamespace(), None, None, tmp, 'g', silent) or os.path.exists(os.path.join(tmp, 'g_outputs.json')):
            bad.append('an engine without a declaration was touched')
        if option(good, None, None, tmp, 'g', silent) != MENU:
            bad.append('no option made')
        d = json.load(open(os.path.join(tmp, 'g_outputs.json')))
        t = d['toggles'].get(MENU, {})
        if (d['default'], t.get('default'), t.get('loading')) != ('g_sprites.nex', 'g_steady.nex', 'g_loading_steady.nex'):
            bad.append('wrong outputs: %s' % d)
        d['toggles'] = {str(i): {} for i in range(nxc.TOGGLES_MAX)}
        json.dump(d, open(os.path.join(tmp, 'g_outputs.json'), 'w'))
        if option(good, None, None, tmp, 'g', silent):
            bad.append('one option too many')
    line = '- New feature: %s\n' % FEATURE
    if problems(good, line) or not problems(good, '') or not problems(SimpleNamespace(STEADY_PASS={}), line):
        bad.append('the declaration check is blind')
    out.append(('steady: the option\'s files and entry, a twin that is none refused, no declaration: nothing', bad))
    f = FRAME
    cases = ((True, [2.0 * f] * 100 + [2.3 * f] * 150 + [2.9 * f] * 50, True), (False, [2.0 * f] * 250 + [3.0 * f] * 50, True),
             (False, [2.26 * f] * 300, True), (False, [2.0 * f] * 100 + [2.3 * f] * 150 + [2.9 * f] * 50, False),
             (False, [2.3 * f] * 50 + [2.9 * f] * 50, True))
    bad = ['case %d: %s' % (i, suits(t, w)) for i, (want, t, w) in enumerate(cases) if suits(t, w)[0] != want]
    log = '[x] U u=1 F=5 C=%d INT\n[x] U u=2 F=6 C=8\n[x] U u=4 F=6 C=80\n' % ((1 << 32) - 8)
    if passes(log) != [2.0]:
        bad.append('the log is read wrong: %s' % passes(log))
    out.append(('steady: which games suit (slows down, not tied to the interrupt, current pace library, enough passes)', bad))
    bad = []
    for slug in declared():
        with open(os.path.join(ROOT, 'games', slug + '.md'), encoding='utf-8') as n:
            bad += ['%s: %s' % (slug, x) for x in problems(importlib.import_module('nexclash.' + slug), n.read())]
    out.append(('steady: the engines that offer it (%s)' % (', '.join(declared()) or 'none'), bad))
    return out


def main(argv):
    if argv[:1] == ['target'] and len(argv) in (2, 3):
        with open(argv[1], encoding='utf-8', errors='replace') as f:
            t = passes(f.read())
        if len(t) < FEW:
            sys.exit('only %d passes in the log: no usual pass' % len(t))
        usual, busy, locked, n = figures(t)
        print('HLIB_STEADY_LINES EQU %d    ; the median of %d passes; a busy pass is %.2f of it, %d%% take whole frames' % (
            round(usual / float(argv[2] if len(argv) > 2 else 224)), n, busy, 100 * locked))
        return 0
    if argv[:1] == ['scan'] and len(argv) == 2:
        for g, busy, ok, why in scan(argv[1]):
            print('%-34s %5.2f  %-4s %s' % (g, busy, 'yes' if ok else 'no', why))
        return 0
    if argv == ['selfcheck']:
        r = selfcheck()
        for n, bad in r:
            print('%-4s %s%s' % ('FAIL' if bad else 'OK', n, ' (%s)' % str(bad)[:600] if bad else ''))
        return any(b for _n, b in r)
    print(__doc__)
    return 2


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
