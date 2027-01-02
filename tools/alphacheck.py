#!/usr/bin/env python3
"""The alpha check: one command, one line an item, a few minutes. All its items passed, the game is an alpha: "It starts, it plays,
and the main figures have their own colours. Nobody has checked it properly." (docs/MARKS.md "Alpha", nexclash/alpha.py)

    python tools/alphacheck.py -d FOLDER [--fast] [--emulator jnext|overspec]
    python tools/alphacheck.py --selfcheck                planted cases, no game data

FOLDER: the run folder of `runner.py init --grade alpha` (stage AL runs this same command). Items, each PASS or FAIL with what to do:
  notes      games/<game>.md: "## Facts" and "## Not tested" are filled, `- Player:` and `- Enemies:` say they are sprites, the drawing
             routines are where the notes say
  files      only the game's own files changed; no game file, no game bytes, no private path, no link outside CREDITS.md
  code       the original bytes stand at every place the build changes (places docs/sites does not name are tried with another byte: it must
             refuse); the engine takes this snapshot and has its required parts
  card       the game's own code never calls the card (the toolkit's save module may)
  no better  no beta or better version of this game is replaced
  build      a plain and a sprite build are made, and the record with their checksums
  same game  (as long as the engine's own comparison: the longest item) the build is made again with the recorded checksums, and 2,000 frames of play are compared: no change to the game
  plays      an emulator of the Next starts the build and plays it for 3,000 frames and more, the original beside it
  figures    sprites are on show in play
  speed      measured against the original, whatever it is, or "not measured" with the reason
The record docs/records/<game>.json is written by this command. --fast: the first five items alone (under a minute; no mark). What an alpha is not
asked is printed once as open for beta. Every rule here is the function another check uses; this file only runs them. Exit 0: alpha; 1: an
item failed (nothing is counted or parked); 2: it could not run.
"""
import argparse
import contextlib
import glob
import io
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [p for p in (ROOT, os.path.join(ROOT, 'tools')) if p not in sys.path]
from nexclash import alpha  # noqa: E402

QUICK = '2000'                  # frames of the short comparison
PLAY = 4810                     # frames the emulator run covers; in at least 3,000 of them the game must be going on
LEAST = 3000
STEP = 37                       # frames between two pictures (tools/playtest.py)
WINDOW = 10                     # pictures looked at together
AGAIN = 1000                    # a second run presses the start keys again this often: a game that ended early goes on
CARD_CALL = re.compile(r'(?im)^[^;#\n]*\brst\s+(?:0x0*8|\$0*8|0*8h?)\b')      # esxDOS / NextZXOS: RST 8
FACTS, OPEN_LIST = 'Facts', 'Not tested'


def field(notes, key):
    import bulkmode
    return bulkmode.field(notes, key)


def section(notes, name):
    """The text of a `## name` section ('' without one)."""
    m = re.search(r'(?ms)^## %s\b[^\n]*\n(.*?)(?=^## |\Z)' % re.escape(name), notes.replace('\r\n', '\n'))
    return m.group(1) if m else ''


# ------------------------------------------------------------------------------------------- the quick items

def notes_problems(notes, disasm=None):
    """What the notes of an alpha lack -> [line]. disasm: address -> instruction of the snapshot (runner.routine_problems)."""
    import runner
    from notesfill import placeholder_lines
    bad = ['still a template line: %s' % x for x in placeholder_lines(notes)[:3]]
    facts = section(notes, FACTS)
    if not runner.ROUTINE_LINE.search(facts):
        bad.append('"## %s" needs a line for each routine that draws a figure: `- Routine 0xADDR: figure plotter. Evidence: 0xADDR <its instruction that '
                   'writes the screen>`' % FACTS)
    elif disasm:
        bad += [x for x in [runner.routine_problems(facts, disasm)] if x]
    for key, what in (('Start state', 'where the game stands when the snapshot starts'), ('Pace start', 'the keys from there into play, e.g. `S` or `1 then ENTER`'),
                      ('Pace keys', 'the keys of play, e.g. `O, P, Q, A, SPACE`')):
        if not field(facts, key):
            bad.append('"## %s" needs `- %s:` (%s)' % (FACTS, key, what))
    for key in ('Player', 'Enemies'):
        said = field(facts, key)
        if not re.search(r'(?i)\bsprites?\b', said) and not (key == 'Enemies' and re.match(r'(?i)none: \w+', said)):
            bad.append('"## %s" needs `- %s: <who>: sprite%s`%s' % (FACTS, key, 's' * (key == 'Enemies'), ' (or `none: why`)' if key == 'Enemies' else
                                                                    ': an alpha\'s main figures are sprites'))
    if not re.search(r'(?m)^\s*[-*]\s+\S.{9,}', section(notes, OPEN_LIST)):
        bad.append('"## %s" needs its list: one line for each thing nobody tried (later levels, two players, sound ...)' % OPEN_LIST)
    return bad


def item_notes(ctx):
    import runner
    notes = runner._notes(ctx)
    if notes is None:
        return ['no games/%s.md' % ctx['slug']]
    simrun, mem = runner.snapshot_view(ctx)
    return notes_problems(notes, lambda a: simrun.disasm(mem, a)[0])


def file_problems(files):
    """{path: bytes} of the branch's changed files -> [line]: game files, embedded game bytes, private paths, named sources."""
    import rulecheck
    from nexclash import handback, userflow
    bad, texts = [], {}
    for rel, data in sorted(files.items()):
        why = 'a game or emulator file' if handback.is_game_data(rel, userflow.GAME_DATA) else handback.content_problem(rel, data)
        if why:
            bad.append('%s: %s: it never goes into the repository' % (rel, why))
            continue
        texts[rel] = data.decode('utf-8', 'replace')
        if handback.scrub_text(texts[rel])[1]:
            bad.append('%s: a path of your computer, an e-mail address or a key is in it' % rel)
    return bad + ['%s:%d: %s' % (p, n, why) for _, p, n, why in rulecheck.credit_hits(texts)]


def item_files(ctx):
    import runner
    from nexclash import handback
    rows = runner.branch_diff()[1] if os.path.isdir(os.path.join(ROOT, '.git')) else (runner.manifest_diff() or [[]])[0]
    files = {}
    for rel in {r[0] for r in rows}:
        with contextlib.suppress(OSError), open(os.path.join(ROOT, rel), 'rb') as f:
            files[rel] = f.read()
    got = handback.tracked_game_files(ROOT)
    return [x for x in (runner._no_stray(ctx), runner._b1_own(ctx)) if x] + ([handback.tracked_refusal(got)] if got else []) + file_problems(files)


def item_code(ctx):
    import doccheck
    import runner
    from nexclash import sites, sitetable
    why = runner._b1_files(ctx)                     # the four files, the sites table registered
    if why:
        return [why]
    table = sitetable.load_any(ctx['slug'])
    bad = ['the snapshot holds other bytes at %s: expected %s, found %s: the build may only change code it knows' % (n, e[:24], (g or 'nothing')[:24])
           for n, e, g in table.check(sites._snapshot(ctx['run']['snapshot']))[:4]]
    return bad + [x for x in (runner._b1_accepts(ctx), runner._dma_lint(ctx), runner._im2_vector(ctx, reports=False), runner._own_rules(ctx)) if x] + \
        doccheck.engine_one(ctx['slug'], strict=False)


def card_problems(files):
    """{path: text} of the game's own code -> the lines that call the card's system."""
    return ['%s:%d: RST 8 calls the card\'s system: an alpha saves only through the toolkit\'s module (docs/SDSAVE.md)' % (p, t[:m.start()].count('\n') + 1)
            for p, t in sorted(files.items()) for m in [CARD_CALL.search(t)] if m]


def own_code(slug):
    out = {}
    for pat in ('nexclash/%s.py', 'nexclash/%s_*.py', 'asm/%s_hooks.asm', 'asm/%s_*.asm'):
        for p in glob.glob(os.path.join(ROOT, *(pat % slug).split('/'))):
            with open(p, encoding='utf-8', errors='replace') as f:
                out[os.path.relpath(p, ROOT).replace(os.sep, '/')] = f.read()
    return out


def better_problems(slug, md5, recs):
    """An alpha never stands in for a version that is checked: this game's own record, or another of the same snapshot."""
    return ['%s is %s already: an alpha would replace it' % (r['name'], (r.get('mark') or {}).get('mark') or 'verified') for r in recs
            if alpha.released(r) and (r['name'] == slug or md5 and ((r.get('inputs') or {}).get('snapshot') or {}).get('md5') == md5)]


def item_better(ctx):
    import runner
    from nexclash import recstore
    recs = recstore.all_records()
    old = runner._git('show', 'origin/main:docs/records/%s.json' % ctx['slug'])          # the record on main, whatever this branch made of it
    with contextlib.suppress(ValueError):
        recs += [json.loads(old.stdout)] if old.returncode == 0 else []
    return sorted(set(better_problems(ctx['slug'], runner._file_md5(ctx['run']['snapshot']), recs)))


FAST = (('notes', item_notes), ('files', item_files), ('code', item_code), ('card', lambda c: card_problems(own_code(c['slug']))), ('no better', item_better))


# ------------------------------------------------------------------------------------------- the record and the short comparison

def run(ctx, argv, log, **env):
    """A toolkit command with the run's own reference folder (env: more settings for it); its whole output goes to FOLDER/alpha/LOG. -> (exit status, text)"""
    env = dict(os.environ, NEXCLASH_REFERENCE=reference(ctx), **env)
    p = subprocess.run([sys.executable] + argv, cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    text = p.stdout + p.stderr
    with open(os.path.join(ctx['alpha'], log), 'w', encoding='utf-8') as f:
        f.write(text)
    return p.returncode, text


def reference(ctx):
    return os.path.join(ctx['rundir'], 'reference')


def said(text, log):
    """The lines of a failed command worth showing."""
    hit = [x.strip() for x in text.splitlines() if re.search(r'\bFAIL|MISMATCH|Error\b|refused|error:', x)]
    return ['%s (log: %s)' % (x[:260], log) for x in (hit or text.strip().splitlines()[-1:] or ['no output'])[:4]]


def spec(ctx, outputs):
    """tools/mkrecord.py's SPEC for this run: nothing to fill in."""
    import runner
    from nexclash import records
    s, r, notes = ctx['slug'], ctx['run'], runner._notes(ctx) or ''
    m = runner.TITLE.match(notes.lstrip().split('\n')[0]) or re.match(r'# (.+?) \((48K|128K)', notes.lstrip())
    game = '%s (%s)' % (m.group(1), m.group(2)) if m else s
    data = [p for p in ('asm/%s_hooks.asm' % s, 'docs/profiles/%s.json' % s, 'docs/sites/%s.json' % s) if os.path.exists(os.path.join(ROOT, p))]
    data += sorted(os.path.relpath(p, ROOT).replace(os.sep, '/') for p in glob.glob(os.path.join(ROOT, 'docs', 'profiles', s + '_*.json')))
    return {'alpha': True, 'name': s, 'game': game, 'doc': s + '.md', 'engine': s, 'snapshot': [r['snapshot'], 'the file given to the runner'],
            'recordings': [[r['rzx'], s + '.rzx', 'verify: the first %s frames' % QUICK]], 'outputs': outputs, 'data': data,
            'shared_data': sorted({x for p in data if p.endswith('.asm') for x in records.asm_includes(p)} - set(data)), 'minutes': 3,
            'verify_note': 'alpha: the engine\'s own verify over the first %s frames' % QUICK,
            'status': {'title': game, 'engine_col': '%s (%s.md)' % (s, s), 'build': '%s (alpha: the main figures as sprites)' % outputs.get('sprites'),
                       'software': 'Alpha: %s frames compared, one emulator run.' % QUICK, 'hardware': 'Not tested.', 'next': 'Everything a beta needs: games/%s.md' % s}}


def loose_bytes(plain, built, executed, named):
    """Addresses of the game's own running code that the build changes and docs/sites does not name with their bytes. executed: [[first, last]]."""
    return [a for lo, hi in executed for a in range(max(lo, 0x4000), hi + 1) if plain[a] != built[a] and a not in named]


def unguarded(ctx, plain, sprites, build=None):
    """The build may change only code it knows. What docs/sites names, the item `code` compares. An engine may name more places in its own way: up to
    three of those are tried, each with another byte there; it has to refuse. build(snapshot) -> did it build? -> [line]"""
    import runner
    from nexclash import loopcheck, sitetable
    try:
        with open(os.path.join(runner._survey_dir(ctx), 'survey.json'), encoding='utf-8') as f:
            executed = json.load(f).get('executed') or []
    except (OSError, ValueError):
        return ['no FOLDER/survey/survey.json: stage A0 makes it']
    table, snap = sitetable.load_any(ctx['slug']), ctx['run']['snapshot']
    _, is128, top, _ = loopcheck._ram_of_snapshot(snap)
    named = {table.site(n) + i for n in table.sites if table.expected(n) for i in range(len(table.expected(n)))}
    loose = loose_bytes(loopcheck._ram_of_nex(plain, top)[0], loopcheck._ram_of_nex(sprites, top)[0], executed, named)
    tried = sorted({loose[0], loose[len(loose) // 2], loose[-1]}) if loose else []

    def other(a):
        """A copy of the snapshot with another byte at a, built: True when the engine took it."""
        from skoolkit import snapmod
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'other' + os.path.splitext(snap)[1])
            with contextlib.redirect_stdout(io.StringIO()):
                snapmod.main(['-p', '%s%d,^85' % ('%d:' % top if is128 and a >= 0xC000 else '', a), snap, p])
            run(ctx, ['nexclash.py', 'auto', '--no-nxc', p, '--no-record', '-o', os.path.join(d, 'out')], 'other_%04X.txt' % a, NEXCLASH_BUILD_ONLY='1')
            return bool(glob.glob(os.path.join(glob.escape(d), 'out', '*_sprites.nex')))
    with ThreadPoolExecutor(3) as pool:
        took = list(pool.map(build or other, tried))
    return ['the build changes %d byte(s) of the game\'s code that docs/sites/%s.json does not name, and at 0x%04X it took a file with another byte there: '
            'name the place with its original bytes' % (len(loose), ctx['slug'], a) for a, t in zip(tried, took) if t]


def item_build(ctx):
    """The build and its record; both kept while the snapshot and the game's own files stay the same."""
    import marks
    import mkrecord
    import runner
    s, r = ctx['slug'], ctx['run']
    out = os.path.join(ctx['rundir'], 'out')
    snap = os.path.join(reference(ctx), s, s + '.z80')
    rec = marks.load(s)
    fresh = rec and (rec.get('built_from') or {}).get('sources') == marks.source_digest(rec) and os.path.isfile(snap) and \
        runner._file_md5(snap) == rec['inputs']['snapshot'].get('md5') == runner._file_md5(r['snapshot'])
    log = os.path.join(ctx['alpha'], '%s.txt')
    if not fresh or not files_of(ctx, rec):
        mkrecord.stage({'name': s, 'snapshot': [r['snapshot'], ''], 'recordings': [[r['rzx'], s + '.rzx', '']]}, reference(ctx))
        for p in glob.glob(os.path.join(glob.escape(out), '*.nex')):
            os.remove(p)
        code, text = run(ctx, ['nexclash.py', 'auto', '--no-nxc', snap, '--no-record', '-o', out], 'build.txt', NEXCLASH_BUILD_ONLY='1')    # as selftest rebuilds
        if code or 'MISMATCH' in text or 'boot simulation error' in text:
            return said(text, log % 'build')
        try:
            with open(os.path.join(out, s + '_outputs.json'), encoding='utf-8') as f:
                plain = json.load(f).get('plain') or s + '.nex'
        except (OSError, ValueError):
            plain = s + '.nex'
        names = {os.path.basename(p) for p in glob.glob(os.path.join(glob.escape(out), '*.nex'))}
        if not {plain, s + '_sprites.nex'} <= names:
            return ['the build has no %s and %s_sprites.nex (it wrote %s): an alpha needs the original and a sprite build' % (plain, s, ', '.join(sorted(names)) or 'nothing')]
        outputs = {'plain': plain, 'sprites': s + '_sprites.nex'}
        outputs.update({n[len(s) + 1:-4]: n for n in sorted(names - set(outputs.values())) if n.startswith(s + '_') and 'diag' not in n})
        why = unguarded(ctx, os.path.join(out, plain), os.path.join(out, s + '_sprites.nex'))
        if why:
            return why
        path = os.path.join(ctx['alpha'], 'SPEC.json')
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(spec(ctx, outputs), f, indent=1)
        seen = ''.join('FAIL %s rebuild %s (got %s)\n' % (s, f, runner._file_md5(os.path.join(out, f))) for f in outputs.values())
        with contextlib.redirect_stdout(io.StringIO()):         # the checksums of the build just made; the comparison below makes it a second time
            mkrecord.main([path, reference(ctx)] + ([] if runner._person_rzx(ctx) else ['--played-by', 'machine']),
                          run=lambda *a, **k: argparse.Namespace(stdout=seen, returncode=0))
        rec = marks.load(s)
    if not files_of(ctx, rec):
        return ['FOLDER/out does not hold the build with the recorded checksums']
    return []


def item_same(ctx):
    """selftest's own rebuild (the recorded checksums again) and its short verify."""
    s = ctx['slug']
    code, text = run(ctx, ['selftest.py', '--game', s, '--verify', '--quick', QUICK], 'compare.txt')
    if code or 'SELFTEST PASSED' not in text or 'no verify recipe' in text:
        return said(text, os.path.join(ctx['alpha'], 'compare.txt'))
    ctx['say']['same game'] = 'made again with the same checksums; %s frames compared, no change to the game' % format(int(QUICK), ',')
    return []


def files_of(ctx, rec):
    """(plain, sprites) of FOLDER/out when they are the record's own builds, by MD5; else None."""
    import runner
    got = []
    for k in ('plain', 'sprites'):
        o = ((rec or {}).get('outputs') or {}).get(k) or {}
        p = os.path.join(ctx['rundir'], 'out', o.get('file') or '-')
        if not os.path.isfile(p) or runner._file_md5(p) != o.get('md5'):
            return None
        got.append(p)
    return got if got[0] != got[1] and runner._file_md5(got[0]) != runner._file_md5(got[1]) else None


# ------------------------------------------------------------------------------------------- the play

def timeline(start, keys, frames, again=0):
    """The keys of one run from the program's start: ([(key names joined by '+', frames)], the frame at which play begins). start:
    `Pace start`, keys: `Pace keys` (as every other check reads them). again: the start keys once more after so many frames of play."""
    import playtest
    from nexclash import pacerun
    from nexclash.simrun import held_at, parse_keys
    sched = parse_keys(pacerun.start_keys(start))
    end = max([b if b is not None else a for a, b, _ in sched] or [0]) + 1
    edges = sorted({0, end} | {a for a, _, _ in sched} | {(b if b is not None else a) + 1 for a, b, _ in sched})
    opening = [('+'.join(sorted(held_at(sched, a))), b - a) for a, b in zip(edges, edges[1:])]
    play, now, k, due = [], 0, 0, again
    keys = [k.split('/')[0] for k in pacerun.default_held(pacerun.held_keys(keys))]
    while now < frames:
        if again and now >= due:
            more = [(x, min(n, 150)) for x, n in opening]
            due = now + sum(n for _, n in more) + again
        else:
            more, k = [(keys[k % len(keys)], playtest.HOLD), ('', playtest.GAP)], k + 1
        play += more
        now += sum(n for _, n in more)
    settle = 150
    return opening + [('', settle)] + play, end + settle


def jnext_run(nex, steps, begin, out, every=4):
    """-> (pictures, sprites shown or None) of one build in JNext, one every STEP frames of play."""
    from nexclash import jnext as J
    os.makedirs(out, exist_ok=True)
    for old in glob.glob(os.path.join(glob.escape(out), 'p*.*')):
        os.remove(old)
    s, now = J.Script(J.start_frame(nex)), 0
    for key, n in steps:
        if key:
            s.hold(now + 1, key.split('+'), n)
        now += n
    count = (now - begin) // STEP
    for i in range(count):
        s.at(begin + i * STEP, '  screenshot "p%03d.png"\n%s' % (i, '' if i % every else '  save_snapshot "p%03d.jns"\n' % i))
    s.exit_at(begin + count * STEP)
    J.run_all([(nex, s.text(), out, begin + count * STEP + 5, J.card(), None)], 900)
    pics, own, last = [], [], None
    for i in range(count):
        p = os.path.join(out, 'p%03d' % i)
        if not os.path.isfile(p + '.png'):
            raise RuntimeError('JNext gave no picture %d of %s (log: %s)' % (i, os.path.basename(nex), os.path.join(out, 'run.log')))
        pics.append(J.png_paper(p + '.png').convert('RGB'))
        if os.path.isfile(p + '.jns'):
            fr = J.Frame(p + '.jns')
            last = bool(fr.on and fr.sprites())
            os.remove(p + '.jns')
        own.append(last)
    return pics, own


def overspec_run(nex, steps, begin, out):
    """The same in OverSpec."""
    from nexclash import overspec
    pics, own, now, due = [], [], 0, begin
    name = {'SYM': 'symbol'}
    with overspec.Machine(os.path.join(out, 'data')) as m:
        m.load(nex)
        for key, n in steps:
            key = '+'.join(name.get(k, k.lower()) for k in key.split('+'))
            while n:
                k = min(n, due - now)
                if k:
                    m.run(k, key)
                now, n = now + k, n - k
                if now == due:
                    pics.append(m.picture())
                    own.append(m.sprites_shown())
                    due += STEP
    return pics, own


def emulator(want=None):
    """-> (name, its run function) or (None, what to set up)."""
    import bulkmode
    from nexclash import overspec
    miss = bulkmode.emu_missing()
    if want != 'overspec' and not miss:
        return 'JNext', jnext_run
    if want != 'jnext' and overspec.program():
        return 'OverSpec', overspec_run
    return None, ('no emulator is set up. Either is enough: OverSpec (https://github.com/jattree/overspec, releases for Windows, Linux and macOS; '
                  '$NEXCLASH_OVERSPEC names the program, no card image needed), or JNext, $NEXCLASH_JNEXT and $NEXCLASH_JNEXT_CARD (docs/CHECKS.md). '
                  'CSpect and MAME are not driven by this check')


def judge_play(keyed, idle, own, plain):
    """The pictures of the build with the play keys, without them, its sprites, and the original's with the same keys -> (plays, sentence). Beyond
    playtest.judge: all through the run the build moves wherever the original moves, so a build that stops late is seen too."""
    import playtest
    ok, why = playtest.judge(keyed, idle, own, plain)
    if not ok:
        return ok, why
    moves = lambda ps, i: any(a != b for a, b in zip(ps[i:i + WINDOW], ps[i + 1:i + WINDOW + 1]))
    wins = list(range(0, len(keyed) - WINDOW, WINDOW))
    still = [i for i in wins if not moves(keyed, i) and moves(plain, i)]
    if len(still) > 1 or wins[-1] in still:
        return False, 'the build stands still %d frames into play while the original goes on: it hangs or has stopped' % (still[0] * STEP)
    going = sum(moves(keyed, i) for i in wins) * WINDOW * STEP
    if going < LEAST:
        return False, 'the game was going on in %d frames only, %d are needed (the original stood still too: the play ended, or the keys do not play it)' % (going, LEAST)
    return True, why


def item_plays(ctx, made=None):
    import playtest
    import runner
    name, go = made or ctx['emulator']
    if not name:
        return [go]
    got = files_of(ctx, ctx['record']())
    if not got:
        return ['no build to start: the item "build" comes first']
    start, keys, _ = runner._pace_inputs(ctx)
    why = ''
    for again in (0, AGAIN):
        steps, begin = timeline(start or '', keys, PLAY, again)
        rest = timeline(start or '', keys, 0)[0] + [('', PLAY // 3)]
        out = os.path.join(ctx['alpha'], 'play%d' % bool(again))
        keyed, own = go(got[1], steps, begin, os.path.join(out, 'build'))
        idle, _ = go(got[1], rest, begin, os.path.join(out, 'no_keys'))
        plain, _ = go(got[0], steps, begin, os.path.join(out, 'original'))
        sheet = os.path.join(ctx['alpha'], 'play.png')
        playtest.sheet([('build', keyed), ('no keys', idle), ('original', plain)], sheet)
        ok, why = judge_play([p.tobytes() for p in keyed], [p.tobytes() for p in idle], own, [p.tobytes() for p in plain])
        ctx['shown'] = (sum(bool(x) for x in own), len(own))
        if ok:
            ctx['evidence'].update(emulator=name, frames=len(keyed) * STEP)
            ctx['say']['plays'] = '%s, %s frames of play, original beside it: %s; look at %s' % (name, format(len(keyed) * STEP, ','), why, sheet)
            return []
    return ['%s: %s. Look at %s; start keys and play keys: the notes\' `Pace start` and `Pace keys`' % (name, why, sheet)]


def item_figures(ctx):
    n, of = ctx.get('shown') or (0, 0)
    if n * 4 < of or not n:
        return ['sprites are on show in %d of %d pictures of play: the main figures must be sprites' % (n, of)]
    ctx['say']['figures'] = 'sprites on show in %d of %d pictures of play' % (n, of)
    return []


def item_speed(ctx, measure=None):
    """Never a FAIL: a figure, or why there is none."""
    import bulkmode
    import speedtest
    got, miss = files_of(ctx, ctx['record']()), bulkmode.emu_missing()
    if not got or miss and not measure:
        r = {'result': '', 'why': 'only JNext measures it, and it is not set up' if got else 'no build'}
    else:
        try:
            r = (measure or speedtest.pair)(got[0], got[1], os.path.join(ROOT, 'games', ctx['slug'] + '.md'), os.path.join(ctx['alpha'], 'speed'))
        except Exception as e:              # noqa: BLE001 - said, never a stop
            r = {'result': '', 'why': '%s: %s' % (type(e).__name__, str(e)[:200])}
    if r.get('result') == speedtest.OK:
        from nexclash import speedtag
        ctx['speed'] = dict({k: r[k] for k in ('pace', 'worst', 'frames', 'updates') if k in r}, how='alpha check (tools/speedtest.py --pair)')
        ctx['say']['speed'] = speedtag.say(r['pace'])
    else:
        ctx['evidence']['speed'] = 'not measured: %s' % str(r.get('why'))[:300]
        ctx['say']['speed'] = ctx['evidence']['speed'] + (
            '. To measure it: `- Pace pass: 0xADDR` in "## Facts", code the game runs once a picture' if 'no game update found' in ctx['evidence']['speed'] else '')
    return []


# ------------------------------------------------------------------------------------------- the check

def check(ctx, fast=False, out=lambda x: print(x, flush=True), items=FAST, slow=None):
    """-> exit status. Every quick item is asked, so all that is to do is seen at once; the slow ones only when those pass."""
    t0, bad, ctx['say'], ctx['evidence'] = time.time(), 0, {}, {'compared': int(QUICK)}
    log = os.path.join(ctx['alpha'], 'RESULT.txt')
    lines = []

    def tell(name, got, took):
        nonlocal bad
        bad += bool(got)
        for x in ['PASS %-9s %s%s' % (name, ctx['say'].get(name, ''), '' if took < 1 else ' (%d s)' % took)] if not got else ['FAIL %-9s %s' % (name, g) for g in got]:
            lines.append(x.rstrip())
            out(x.rstrip())

    def ask(name, fn):
        t, buf = time.time(), io.StringIO()
        try:
            with contextlib.redirect_stdout(buf) if name in dict(items) else contextlib.nullcontext():      # the reused steps' own prints
                got = fn(ctx)
        except (Exception, SystemExit) as e:        # noqa: BLE001 - said with its item, never a pass
            got = ['could not be checked: %s: %s' % (type(e).__name__, str(e)[:300])]
        return name, got, time.time() - t
    for name, fn in items:
        tell(*ask(name, fn))
    if not bad and not fast:
        first, rest = (slow or SLOW)[0], (slow or SLOW)[1:]
        tell(*ask(*first))
        if not bad:
            with ThreadPoolExecutor(3) as pool:                                          # a comparison and two emulator runs, side by side
                for f in as_completed([pool.submit(ask, *x) for x in rest]):
                    tell(*f.result())
            if not bad:
                tell(*ask('figures', item_figures))
    end = 'ALPHA CHECK: %s (%d s)' % ('%d item(s) to do; then run this again (nothing is counted)' % bad if bad else
                                       'the quick items pass; without --fast it checks the rest and gives the mark' if fast else 'PASS', time.time() - t0)
    if not bad and not fast:
        lines.append(ctx['mark']())
        out(lines[-1])
        lines.append('OPEN FOR BETA, none of it a stop: ' + '; '.join(alpha.OPEN.values()))
        out(lines[-1])
    out(end)
    with open(log, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines + [end]) + '\n')
    return 1 if bad else 0


SLOW = (('build', item_build), ('same game', item_same), ('plays', item_plays), ('speed', item_speed))


def context(folder, want=None):
    """The run folder's context as the runner's own steps take it -> (ctx, None) or (None, why)."""
    import marks
    import runner
    run_ = runner.load(folder)
    if not run_:
        return None, 'no RUN.json in %s: is the path right? (a new game: %s)' % (folder, runner.command(folder, 'init --grade alpha --snapshot GAME.z80 --rzx PLAY.rzx'))
    if run_.get('grade') != alpha.MARK:
        return None, 'this run is for a beta: ' + runner.command(folder, 'check --timeout 540')
    if not run_.get('snapshot') or not os.path.isfile(run_['snapshot']):
        return None, 'the run\'s snapshot is not there: runner.py check --snapshot FILE'
    if not run_.get('rzx') and os.path.isfile(runner._machine_rzx({'rundir': folder})):
        run_['rzx'] = runner._machine_rzx({'rundir': folder})
    if not run_.get('rzx') or not os.path.isfile(run_['rzx']):
        return None, 'the comparison needs a recording: runner.py check --rzx FILE (stage A0 makes one when there is none)'
    ctx = runner.context(folder, run_, runner.ALPHA_STAGES, 'AL')
    ctx.update(alpha=os.path.join(folder, 'alpha'), emulator=emulator(want), record=lambda: marks.load(run_['game']))
    ctx['mark'] = lambda: marks.alpha_passed(ROOT, run_['game'], ctx['evidence'], ctx.get('speed'))
    os.makedirs(ctx['alpha'], exist_ok=True)
    return ctx, None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('-d', '--dir', default='.')
    ap.add_argument('--fast', action='store_true', help='the quick items alone')
    ap.add_argument('--emulator', choices=('jnext', 'overspec'), help='default: JNext when it is set up, else OverSpec')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        bad = selfcheck()
        print('\n'.join('FAIL ' + x for x in bad) or 'alphacheck selfcheck: PASS')
        return 1 if bad else 0
    ctx, why = context(os.path.abspath(a.dir), a.emulator)
    if why:
        print('alphacheck: ' + why)
        return 2
    return check(ctx, a.fast)


GOOD_NOTES = """# Zed (48K, a made-up game)

## Facts
- Start state: the title screen
- Pace start: S
- Pace keys: O, P, SPACE
- Player: the ape: sprite, green
- Enemies: soldiers: sprites, white
- Routine 0x9000: figure plotter. Evidence: 0x9003 LD (HL),A

## Patch plan
- Approved: 2026-12-31, yes, green is fine

## Not tested
- the levels after the second, two players, a real Next
"""


def selfcheck():
    """Every MUST of an alpha broken once is refused, every MAY is let through and named, and a beta stays as it was. -> failures"""
    import copy
    import tempfile
    import marks
    import runner
    from nexclash import scout
    bad = alpha.selfcheck() + scout.selfcheck()

    def want(ok, what):
        if not ok:
            bad.append(what)
    dis = lambda a: 'LD (HL),A' if a == 0x9003 else 'NOP'
    has = lambda text, word: any(word in x for x in notes_problems(text, dis))
    want(not notes_problems(GOOD_NOTES, dis), 'good notes refused: %s' % notes_problems(GOOD_NOTES, dis))
    for old, new, word in (('- Player: the ape: sprite, green', '- Player: the ape: as in the original', 'Player'), ('- Enemies: soldiers: sprites, white\n', '', 'Enemies'),
                           ('- the levels after the second, two players, a real Next\n', '', 'Not tested'), ('0x9003 LD (HL),A', '0x9004 LD (HL),A', '9004'),
                           ('- Start state: the title screen\n', '', 'Start state'), ('- Pace start: S\n', '', 'Pace start'), ('- Pace keys: O, P, SPACE\n', '', 'Pace keys'),
                           ('- Routine 0x9000: figure plotter. Evidence: 0x9003 LD (HL),A\n', '', 'Routine'), ('the title screen', '<where it stands>', 'template')):
        want(has(GOOD_NOTES.replace(old, new), word), 'notes without %s passed' % word)
    want(not notes_problems(GOOD_NOTES.replace('soldiers: sprites, white', 'none: a puzzle'), dis), 'a game with no enemies refused')
    text = b'a line of text\n'
    for rel, data, ok in (('games/zed.md', text, True), ('games/zed.z80', text, False), ('games/zed.md', b'see C:' + b'\\Users\\pat\\zed\n', False),
                          ('games/zed.md', b'from https://github.com' + b'/someone/zed-source\n', False),
                          ('nexclash/zed.py', b'D = bytes.fromhex("' + b'3e07d3fe' * 400 + b'")\n', False)):
        want(bool(file_problems({rel: data})) != ok, 'file rule: %s %r' % (rel, data[:40]))
    want(card_problems({'a.asm': ' nop\n rst 8\n'}) and card_problems({'a.asm': 'x: RST $08 ; save\n'}) and not card_problems({'a.asm': '; rst 8\n rst 0x38\n'}), 'card rule')
    rec = lambda name, mark, md5='m': {'name': name, 'mark': {'mark': mark} if mark else None, 'inputs': {'snapshot': {'md5': md5}}}
    want(better_problems('zed', 'm', [rec('zed', 'beta', 'x')]) and better_problems('zed', 'm', [rec('old', 'silver')]) and
         not better_problems('zed', 'm', [rec('zed', 'alpha'), rec('old', 'beta', 'x'), rec('new', None)]), 'an alpha beside a better version')

    n = PLAY // STEP
    move, still = list(range(n)), [0] * n
    hang = move[:60] + [59] * (n - 60)
    own = [True] * n
    want(judge_play(move, [-1] * n, own, move)[0], 'a good run refused: %s' % (judge_play(move, [-1] * n, own, move),))
    for what, args in (('a build that hangs in play', (hang, [-1] * n, own, move)), ('no sprites', (move, [-1] * n, [False] * n, move)),
                       ('keys that do nothing', (move, move, own, move)), ('a still build', (still, still, own, move)),
                       ('a game that ends early', (hang, [-1] * n, own, hang[:30] + [29] * (n - 30))), ('a short run', (move[:50], [-1] * 50, own[:50], move[:50]))):
        want(not judge_play(*args)[0], what + ' passed')
    steps, begin = timeline('S', 'O, P', PLAY)
    want(steps[0][0] == '' and any(k == 'S' for k, _ in steps) and sum(f for _, f in steps) >= begin + PLAY and any(k == 'P' for k, _ in steps), 'the key plan')
    want(sum(k == 'S' for k, _ in timeline('S', 'O', PLAY, AGAIN)[0]) > 2, 'the start keys pressed again')
    ram = [0] * 0x9010
    new = list(ram)
    new[0x9000] = new[0x9005] = new[0x8000] = 1
    want(loose_bytes(ram, new, [[0x8800, 0x900F]], {0x9000}) == [0x9005], 'the changed code no site names')
    fresh = lambda: {'say': {}, 'evidence': {}, 'shown': (1, 100)}
    want(item_figures(fresh()) and not item_figures(dict(fresh(), shown=(90, 100))), 'sprites on show')

    with tempfile.TemporaryDirectory() as tmp:
        calls = []
        ctx = lambda: {'alpha': tmp, 'shown': (9, 9), 'mark': lambda: calls.append('mark') or 'MARK: alpha'}
        fine = lambda name: (name, lambda c: calls.append(name) or [])
        said_ = []
        go = lambda items, slow, fast=False: (calls.clear(), said_.clear(), check(ctx(), fast, said_.append, items, slow))[2]
        slow = [fine('build'), fine('same game'), fine('plays'), fine('speed')]
        want(go([fine('notes')], slow) == 0 and calls[-1] == 'mark' and any('OPEN FOR BETA' in x and all(w in x for w in alpha.OPEN.values()) for x in said_), 'a good alpha: %s' % said_)
        want(go([('notes', lambda c: ['no']), fine('files')], slow) == 1 and calls == ['files'], 'a quick fail must show all quick items and start nothing slow')
        want(go([fine('notes')], [('build', lambda c: ['no'])] + slow[1:]) == 1 and 'mark' not in calls and 'plays' not in calls, 'no build, and it went on')
        want(go([fine('notes')], [slow[0], ('same game', lambda c: ['changed'])] + slow[2:]) == 1 and 'mark' not in calls, 'a changed game got its mark')
        want(go([fine('notes')], [slow[0], ('plays', lambda c: 1 / 0), slow[3]]) == 1 and 'mark' not in calls, 'an item that crashed passed')
        want(go([fine('notes')], slow, True) == 0 and 'mark' not in calls, '--fast gave a mark')

        # the mark: only from here, raised by B2 alone, kept by a fault, gone from the rules at beta
        os.makedirs(os.path.join(tmp, 'docs', 'records'))
        p = os.path.join(tmp, 'docs', 'records', 'zed.json')
        with open(p, 'w', encoding='utf-8') as f:
            json.dump({'name': 'zed', 'game': 'Zed', 'engine': 'zed', 'outputs': {'plain': {'file': 'zed.nex', 'md5': '0' * 32}, 'sprites': {'file': 'zed_sprites.nex', 'md5': '1' * 32}}}, f)
        ev = {'emulator': 'OverSpec', 'frames': 3700, 'compared': 2000}
        marks.alpha_passed(tmp, 'zed', dict(ev), {'pace': 0.5, 'how': 'x', 'worst': 0.4, 'frames': 9, 'updates': 9}, '2026-01-01')
        r = marks.load('zed', tmp)
        want(alpha.shown(r) and not marks.problems(r) and set(alpha.let_off(r)) == set(alpha.OPEN) and marks.alpha_stale(r, tmp) is None, 'the mark of an alpha: %s' % marks.problems(r))
        want(alpha.title('Zed', r) == '[ALPHA] Zed' and alpha.idle(r) and marks.alpha_stale(dict(r, outputs={'sprites': {'md5': '2' * 32}}), tmp), 'title, six months, another build')
        for what, k in (('without its emulator run', 'emulator'), ('without its comparison', 'compared')):
            thin = copy.deepcopy(r)
            del thin['mark']['history'][-1]['evidence'][k]
            want(marks.problems(thin), 'an alpha ' + what)
        import feasibility
        from nexclash import records
        want('looking for someone' in records.mark_cell(r) and 'looking for someone' not in records.mark_cell(dict(r, mark={'mark': 'beta', 'version': '1.0'})), 'the lists: %s' % records.mark_cell(r))
        later = dict(copy.deepcopy(r), status={'version': '1.1'}, outputs={'sprites': {'md5': '3' * 32}})
        later['mark'] = {k: v for k, v in later['mark'].items() if k != 'board'}
        marks.demote(later, 'it stops', 'a player\'s report of 2026-02-01', '1.1', '2026-02-01', tmp, False)
        want(marks.shown(later).startswith('alpha') and alpha.let_off(later), 'a proven regression of an alpha: %s' % marks.shown(later))
        import learncheck
        want(learncheck.alpha_docs([dict(r, doc='z.md'), dict(r, doc='y.md'), {'doc': 'y.md'}]) == {'games/z.md'}, 'whose lessons are open')
        asked = lambda now, was: bool(feasibility.check_records({'z.json': now}, was, tmp))
        want(not asked(r, {}) and asked(dict(r, mark=None), {}) and asked(dict(r, mark={'mark': 'beta'}), {'z.json': r}), 'the feasibility evidence: an alpha has it open, its beta is asked')
        marks.stage_passed(tmp, 'zed', 'B2')
        r = marks.load('zed', tmp)
        want(marks.level(r) == 'beta' and not alpha.let_off(r) and alpha.title('Zed', r) == 'Zed', 'B2 raises an alpha: %s' % marks.level(r))

        # the runner: a beta run is what it was, an alpha run has its own stages, `grade beta` starts at the first thing left out
        def cli(folder, *argv):
            with contextlib.redirect_stdout(io.StringIO()) as so:
                code = runner.main(['-d', os.path.join(tmp, folder)] + list(argv))
            return code, so.getvalue(), runner.load(os.path.join(tmp, folder)) or {}
        slug = 'zedalphatest'
        plain, same, al = (cli(d, 'init', slug, *g) for d, g in (('b0', ()), ('b1', ('--grade', 'beta')), ('a', ('--grade', 'alpha'))))
        want('grade' not in plain[2] and {k: v for k, v in plain[2].items() if k != 'started'} == {k: v for k, v in same[2].items() if k != 'started'}, 'a beta run changed')
        want(al[2].get('grade') == 'alpha' and list(al[2]['attempts']) == ['A0', 'A1', 'AL'], 'an alpha run: %s' % al[2])
        want(len(cli('a', 'next')[1]) < len(cli('b0', 'next')[1]) and cli('a', 'mode', 'bulk', '--answers', p)[0] == 2, 'an alpha\'s `next`, and no bulk mode')
        runner.save(os.path.join(tmp, 'b0'), dict(plain[2], once={'A0': [1]}))
        want(cli('b0', 'grade', 'alpha')[0] == 2, 'a beta run that has begun taken down to alpha')
        up = cli('a', 'grade', 'beta')
        want(up[0] == 0 and 'grade' not in up[2] and up[2]['stage'] == 'A0' and not up[2]['passed'] and list(up[2]['attempts']) == list(runner.STAGES), 'grade beta: %s' % up[1])
    notes = runner.beta_notes(open(os.path.join(ROOT, *runner.ALPHA_NOTES), encoding='utf-8').read(),
                              open(os.path.join(ROOT, 'tools', 'templates', 'game_notes.md'), encoding='utf-8').read())
    want(not field(notes, 'Approved') and all(x in notes for x in ('## Lessons', '- Decision:', '- Chosen:', '## Facts')), 'the notes of an alpha that goes on to beta')
    return bad


if __name__ == '__main__':
    sys.exit(main())
