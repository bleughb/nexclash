"""Sites tables: the command, the enforcement check and its planted-fault selfchecks (docs/SITES.md).

    python -m nexclash.sites list GAME             the table: name, bank:address, bytes, mask, note
    python -m nexclash.sites check GAME SNAPSHOT   footprint: exit 0 all sites match, 3 differing sites listed, 1 usage / error
    python -m nexclash.sites equ GAME              the table as EQU lines (the hook assembly include)
    python -m nexclash.sites unclash GAME          rename every site name that is the start of another (a game without a record)
    python -m nexclash.sites rules                 the enforcement check (selftest.py --rules runs it)

Development only (records.DEV_ONLY): no game depends on this module. The runtime API an engine imports is
nexclash/sitetable.py; the hardware names are nexclash/hwaddr.py.

The check, for every game with a table docs/sites/<engine>.json (engine = a module of nexclash/engines.py):
  1. the table is valid and every name is standard (docs/sites/vocabulary.json) or `local.`;
  2. nexclash/<engine>.py, nexclash/<engine>_verify.py, asm/<engine>_hooks.asm and the table's "files" hold no
     game-address literal: an integer 0x4000-0xFFFF (hex, $hex, hexh or decimal), or a hardware value of
     hwaddr (ports, NR numbers from 0x100 up), except 0xFFFF (a mask) and the exemptions in docs/sites/exemptions.json
     ("literals": file + literal or pattern + why). Take the value from site() / SITE_* / hwaddr / HW_*;
  3. `site('name')` calls name a site the table has;
  4. an exemption without a written reason, or one that matches nothing now (stale), fails;
  5. an engine without a table must be in docs/sites/grandfathered.json (the engines that existed when the rule
     was made) or have an engine exemption ("engines": name + why); the list only shrinks: a name that now has a
     table, or is not an engine, fails, and a name added since the merge base on origin/main fails.
"""
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

from . import hwaddr, sitetable as ST

ROOT = ST.ROOT
IGNORE = {0xFFFF}
MIN_WHY = 15


# ---------------------------------------------------------------- literal scan
def _hw_values():
    out = {}
    for k, v in hwaddr.names().items():     # the first name of a value wins
        if v >= 0x100:
            out.setdefault(v, k)
    return out


def _flag(value):
    return (0x4000 <= value <= 0xFFFF and value not in IGNORE) or value in _hw_values()


def scan_python(text):
    """-> [(line, value, source line)] of int literals that are game addresses or hardware values."""
    lines = text.splitlines()
    out = []
    for n in ast.walk(ast.parse(text)):
        if isinstance(n, ast.Constant) and type(n.value) is int and _flag(n.value):
            out.append((n.lineno, n.value, lines[n.lineno - 1].strip()))
    return sorted(out)


_ASM_NUM = re.compile(
    r"(?<![\w.$%])(?:0[xX]([0-9A-Fa-f]+)|\$([0-9A-Fa-f]+)|#([0-9A-Fa-f]{2,})|0[bB]([01]+)|%([01]{8,})|([01]{8,})[bB]"
    r"|([0-7]+)[qQoO]|([0-9][0-9A-Fa-f]*)[hH]|(\d{4,}))(?![\w.])")
_BASES = (16, 16, 16, 2, 2, 2, 8, 16, 10)


def scan_asm(text):
    """-> [(line, value, source line)] for sjasmplus source (hex 0x / $ / # / h, binary 0b / % / b, octal q / o,
    decimal): comments and string / character literals are skipped."""
    out = []
    for i, raw in enumerate(text.splitlines(), 1):
        code = re.sub(r'"[^"]*"|\'[^\']*\'', '""', raw)
        code = code.split(';', 1)[0]
        if code.lstrip().startswith('//'):
            continue
        for m in _ASM_NUM.finditer(code):
            for g, base in zip(m.groups(), _BASES):
                if g:
                    v = int(g, base)
                    if _flag(v):
                        out.append((i, v, raw.strip()))
                    break
    return out


MARK_PY = re.compile(r'#\s*not-address:(.*)$')
MARK_ASM = re.compile(r';\s*not-address:(.*)$')


def _marker(src, asm):
    """The reason after a `not-address:` tag on the source line (comment `#` / `;`), '' for a tag without one, None
    when there is no tag."""
    m = (MARK_ASM if asm else MARK_PY).search(src)
    return None if not m else m.group(1).strip()


def real_words(text, n=3):
    """True when text holds at least n words of letters and is not filler (a repeated character)."""
    return len(re.findall(r'[A-Za-z]{2,}', text or '')) >= n and len(set(re.sub(r'\W', '', text).lower())) >= 6


# ---------------------------------------------------------------- the check
def _load_json(path, default):
    return json.load(open(path, encoding='utf-8')) if os.path.exists(path) else default


def _parse_lit(s):
    try:
        return int(str(s).replace('$', '0x'), 0)
    except ValueError:
        return None


_PROBES = ('', 'x', 'LD HL,0x8000', 'A = 0x1234', 'foo bar baz', 'call 0x9ABC')


def pattern_problem(pat):
    """Why an exemption pattern is too broad (it must name the literal's own line), or ''."""
    try:
        rx = re.compile(pat)
    except re.error as e:
        return 'not a regular expression (%s)' % e
    if len(re.sub(r'[^A-Za-z0-9_]', '', pat)) < 3:
        return 'fewer than 3 literal characters'
    if sum(1 for s in _PROBES if rx.search(s)) >= 4:
        return 'matches almost any line'
    return ''


def exemption_problems(ex, root=None):
    """-> problems of the exemption list itself (reasons, breadth, engine entries)."""
    bad = []
    for e in ex.get('literals', []):
        who = '%s %s' % (e.get('file'), e.get('literal') or e.get('pattern'))
        if not e.get('file') or not (e.get('literal') or e.get('pattern')):
            bad.append('exemption %r: needs file and literal or pattern' % e)
            continue
        if e.get('literal') and e.get('pattern'):
            bad.append('exemption %s: give a literal or a pattern, not both' % who)
        if not real_words(e.get('why')):
            bad.append('exemption %s: no written justification (why: at least 3 words saying why)' % who)
        if e.get('pattern') and pattern_problem(e['pattern']):
            bad.append('exemption %s: pattern too broad: %s' % (who, pattern_problem(e['pattern'])))
        if e.get('literal') and _parse_lit(e['literal']) is None:
            bad.append('exemption %s: literal is not a number' % who)
    for e in ex.get('engines', []):
        files = e.get('files')
        if not e.get('engine') or not real_words(e.get('why')):
            bad.append('engine exemption %r: needs engine and a written justification (why)' % e)
        elif not files or not isinstance(files, list):
            bad.append('engine exemption %s: list what is exempt ("files": the engine files)' % e['engine'])
        elif root is not None:
            bad += ['stale engine exemption %s: %s does not exist' % (e['engine'], f) for f in files
                    if not os.path.exists(os.path.join(root, f))]
    return bad


def literal_problems(table, files, ex, used, markers=None):
    """files {repo path: text}; ex = exemptions dict; used = set the exemptions that matched are added to (as ids);
    markers = list that collects (path, line, value, reason) of `not-address:` tags. -> problems."""
    bad = []
    names = set(table.sites)
    for path, text in sorted(files.items()):
        asm = path.endswith('.asm')
        try:
            hits = scan_asm(text) if asm else scan_python(text)
        except SyntaxError as e:
            bad.append('%s: not parseable (%s)' % (path, e))
            continue
        pats = {}
        for line, value, src in hits:
            mark = _marker(src, asm)
            if mark is not None:
                if real_words(mark, 2):
                    if markers is not None:
                        markers.append((path, line, value, mark))
                else:
                    bad.append('%s:%d: not-address tag without a reason (two words at least)' % (path, line))
                continue
            ok = False
            for i, e in enumerate(ex.get('literals', [])):
                if e.get('file') != path:
                    continue
                if (e.get('literal') and _parse_lit(e['literal']) == value) or \
                        (e.get('pattern') and not pattern_problem(e['pattern']) and re.search(e['pattern'], src)):
                    used.add(i)
                    ok = True
                    if e.get('pattern'):
                        pats.setdefault(i, []).append(line)
            if not ok:
                hw = _hw_values().get(value)
                bad.append('%s:%d: literal 0x%X in game code: %s  [%s]' % (
                    path, line, value, src[:70],
                    'hardware: use hwaddr.%s / HW_%s' % (hw, hw) if hw else
                    'take it from the sites table: site() / SITE_*; a size or mask: tag the line `not-address: reason`'))
        for i, lines in pats.items():
            if len(hits) >= 3 and len(lines) == len(hits):
                bad.append('%s: exemption pattern %r matches every literal of the file: name the literal' % (
                    path, ex['literals'][i]['pattern']))
        if not asm:
            for n in ast.walk(ast.parse(text)):
                if isinstance(n, ast.Call) and getattr(n.func, 'attr', getattr(n.func, 'id', '')) == 'site' and n.args \
                        and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str) \
                        and n.args[0].value not in names:
                    bad.append("%s:%d: site(%r) is not in the %s sites table" % (path, n.lineno, n.args[0].value, table.game))
        else:
            for m in re.finditer(r'\bSITE_[A-Z0-9_]+', re.sub(r';.*', '', text)):
                if m.group(0) not in table.equates():
                    bad.append('%s: %s is not a name the sites table exports' % (path, m.group(0)))
    return bad


def engine_modules(root=ROOT):
    from . import enginerows
    return enginerows.names(root)


def own_index(root):
    """What game_files() looks up, read once for all engines: -> ({'nexclash': [file], 'asm': [file]}, {module: [record]})."""
    names = {sub: [f for f in os.listdir(os.path.join(root, sub)) if f.endswith(ext)] if os.path.isdir(os.path.join(root, sub)) else []
             for sub, ext in (('nexclash', '.py'), ('asm', '.asm'))}
    rd, by = os.path.join(root, 'docs', 'records'), {}
    for f in sorted(os.listdir(rd)) if os.path.isdir(rd) else []:
        try:
            rec = json.load(open(os.path.join(rd, f), encoding='utf-8'))
        except ValueError:
            continue
        for m in set(rec.get('modules', [])) if isinstance(rec, dict) else ():
            by.setdefault(m, []).append(rec)
    return names, by


def game_files(root, engine, table, index=None):
    """The game's own files: nexclash/<e>.py and <e>_*.py, every module and asm file of its records, asm/<e>*.asm,
    the table's own `files`. Not those of a game with a sites table whose name only begins the same (saboteur, saboteur_ii)."""
    cand = set(table.data.get('files', []))
    sd = os.path.join(root, 'docs', 'sites')
    other = tuple(f[:-5] for f in (os.listdir(sd) if os.path.isdir(sd) else []) if f.endswith('.json') and f.startswith(engine + '_'))
    names, by = index or own_index(root)
    for sub, ext in (('nexclash', '.py'), ('asm', '.asm')):
        cand |= {'%s/%s' % (sub, f) for f in names[sub] if (f == engine + ext or f.startswith(engine + '_'))
                 and not any(f == o + ext or f.startswith(o + '_') for o in other)}
    for rec in by.get(engine, []):
        cand |= {'nexclash/%s.py' % m for m in rec.get('modules', []) + rec.get('own_modules', []) if m not in ('sitetable', 'hwaddr')}
        cand |= {x for x in rec.get('data', []) if x.endswith('.asm')}
    return {p: open(os.path.join(root, p), encoding='utf-8').read() for p in sorted(cand) if os.path.exists(os.path.join(root, p))}


def base_grandfathered(root):
    """-> ('ok', set) the grandfather list at the merge base with origin/main; ('intro', None) when the base has no
    docs/sites at all (the change that introduces them); ('unreadable', why) without git, a shallow clone, no ref."""
    def git(*a):
        return subprocess.run(['git'] + list(a), cwd=root, capture_output=True, text=True, timeout=30)
    try:
        base = git('merge-base', 'HEAD', 'origin/main')
        if base.returncode:
            return 'unreadable', 'no merge base with origin/main (shallow clone or no ref)'
        sha = base.stdout.strip()
        shown = git('show', sha + ':docs/sites/grandfathered.json')
        if shown.returncode == 0:
            return 'ok', set(json.loads(shown.stdout)['engines'])
        if git('cat-file', '-e', sha + ':docs/sites/vocabulary.json').returncode:
            return 'intro', None
        return 'unreadable', 'grandfathered.json missing at the merge base'
    except (OSError, ValueError, subprocess.SubprocessError, KeyError) as e:
        return 'unreadable', str(e)


def base_file(root, rel):
    """-> ('ok', text) of `rel` at the merge base with origin/main; ('intro', None) when the base lacks the file (the
    change that introduces it); ('unreadable', why) without git, a shallow clone, no ref."""
    man = os.path.join(root, 'MANIFEST.json')
    if not os.path.exists(os.path.join(root, '.git')) and os.path.exists(man):
        # a release zip has no history: its base is the release itself, so the file must be the released one, unchanged
        import hashlib
        try:
            want = json.load(open(man, encoding='utf-8'))['files'].get(rel)
            data = open(os.path.join(root, rel), 'rb').read()
        except (OSError, ValueError, KeyError) as e:
            return 'unreadable', str(e)
        if want is None:
            return 'intro', None
        if hashlib.md5(data).hexdigest() != want:
            return 'unreadable', rel + ' differs from the release (MANIFEST.json): a release zip may not change it'
        return 'ok', data.decode('utf-8')
    def git(*a):
        return subprocess.run(['git'] + list(a), cwd=root, capture_output=True, text=True, timeout=30)
    try:
        base = git('merge-base', 'HEAD', 'origin/main')
        if base.returncode:
            return 'unreadable', 'no merge base with origin/main (shallow clone or no ref)'
        sha = base.stdout.strip()
        shown = git('show', sha + ':' + rel)
        if shown.returncode == 0:
            return 'ok', shown.stdout
        if git('cat-file', '-e', sha + ':nexclash/sites.py').returncode == 0:
            return 'intro', None
        return 'unreadable', rel + ' unreadable at the merge base'
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        return 'unreadable', str(e)


def audit_found(root=ROOT):
    from nexclash import hooklib
    """The offenders the two audits find now, as {audit: {file: count}}: a single LD A,I trusted for IFF (not the
    harness's control), and fixed NEXTREG 7 writes beyond a file's SPEED_LEGACY pin."""
    iff = {}
    for f, _, _, v in hooklib.iff_audit(root):
        if v in ('once', 'pair') and not f.endswith('hlib_selftest.asm'):
            iff[os.path.basename(f)] = iff.get(os.path.basename(f), 0) + 1
    sp = {f: len(w) - hooklib.SPEED_LEGACY.get(f, 0) for f, w in hooklib.speed_audit(root).items()}
    return {'iff': iff, 'speed': {f: n for f, n in sp.items() if n > 0}}


def audit_open_problems(found, openl, base):
    """docs/audit_open.json: the known offenders left, by audit, shrink-only. `found` = audit_found(), `openl` = the
    list now, `base` = the list at the merge base (a dict, or None when the file is new there). -> failures"""
    bad = []
    for kind in sorted(found):
        have, pin, was = found[kind], openl.get(kind, {}), (base or {}).get(kind)
        for f in sorted(have):
            if f not in pin:
                bad.append('%s audit: %s is not on docs/audit_open.json (%d new offenders: fix them, the list never grows)'
                           % (kind, f, have[f]))
            elif have[f] > pin[f]:
                bad.append('%s audit: %s has %d offenders, %d open: the list never grows!' % (kind, f, have[f], pin[f]))
        for f in sorted(pin):
            if have.get(f, 0) < pin[f]:
                bad.append('%s audit: docs/audit_open.json pins %d for %s, %d found: lower it (or remove the file)!'
                           % (kind, pin[f], f, have.get(f, 0)))
            if was is not None and pin[f] > was.get(f, 0):
                bad.append('%s audit: docs/audit_open.json %s rose from %d to %d since the merge base (shrink-only)!'
                           % (kind, f, was.get(f, 0), pin[f]))
    return bad


def own_open_problems(openl, base, source):
    """docs/audit_open.json "own": engines under way before lookcheck.own() was asked for, shrink-only. source(engine) -> its text, or None
    (not merged yet). -> failures"""
    from nexclash import lookcheck
    bad = ['docs/audit_open.json own: %s was added since the merge base (shrink-only)!' % e
           for e in openl.get('own', []) if base and 'own' in base and e not in base['own']]
    return bad + ['docs/audit_open.json own: %s needs its place no more: take it out!' % e
                  for e in openl.get('own', []) if source(e) is not None and not lookcheck.unasked(source(e))]


def audit_open_check(root=ROOT):
    """-> (one line, failures) for selftest --rules: both audits against docs/audit_open.json and its merge base."""
    from nexclash import hooklib
    openl = json.load(open(os.path.join(root, 'docs', 'audit_open.json'), encoding='utf-8'))
    status, what = base_file(root, 'docs/audit_open.json')
    base = json.loads(what) if status == 'ok' else None
    bad = audit_open_problems(audit_found(root), openl, base)

    def source(e):
        p = os.path.join(root, 'nexclash', e + '.py')
        return open(p, encoding='utf-8', errors='replace').read() if os.path.exists(p) else None
    bad += own_open_problems(openl, base, source)
    from nexclash import laterparts
    names = [f[:-5] for f in os.listdir(os.path.join(root, 'docs', 'records')) if f.endswith('.json')]
    notes = {}
    for g in openl.get('later_parts', {}):
        q = os.path.join(root, 'games', g + '.md')
        notes[g] = open(q, encoding='utf-8').read() if os.path.exists(q) else ''
    bad += laterparts.list_problems(openl.get('later_parts', {}), None if base is None or 'later_parts' not in base else base['later_parts'], notes, names)
    if status == 'unreadable':
        bad.append('docs/audit_open.json could not be compared with the merge base (%s): the shrink-only list needs '
                   'the full history of origin/main' % what)
    n = {k: sum(openl.get(k, {}).values()) for k in ('iff', 'speed')}
    return ('audits: %d known offenders still open (%d IFF, %d speed; docs/audit_open.json, real defects)'
            % (sum(n.values()), n['iff'], n['speed']), bad)


def _t_audit_open_rules():
    """audit_open_problems on made-up lists, with planted faults. -> failures"""
    found = {'iff': {'a.asm': 2}, 'speed': {'b.asm': 3}}
    ok = {'iff': {'a.asm': 2}, 'speed': {'b.asm': 3}}
    cases = (('same as found', found, ok, ok, 0), ('no base (file is new)', found, ok, None, 0),
             ('a new offender file', {'iff': {'a.asm': 2, 'c.asm': 1}, 'speed': {'b.asm': 3}}, ok, ok, 1),
             ('a raised count', {'iff': {'a.asm': 3}, 'speed': {'b.asm': 3}}, ok, ok, 1),
             ('a stale pin', {'iff': {'a.asm': 1}, 'speed': {'b.asm': 3}}, ok, ok, 1),
             ('a fixed file left in the list', {'iff': {}, 'speed': {'b.asm': 3}}, ok, ok, 1),
             ('a pin raised with the offenders', {'iff': {'a.asm': 3}, 'speed': {'b.asm': 3}},
              {'iff': {'a.asm': 3}, 'speed': {'b.asm': 3}}, ok, 1),
             ('a file added to the list', {'iff': {'a.asm': 2, 'c.asm': 1}, 'speed': {'b.asm': 3}},
              {'iff': {'a.asm': 2, 'c.asm': 1}, 'speed': {'b.asm': 3}}, ok, 1))
    bad = []
    parts = "RECOLOUR = {'roles': {}}"
    for name, now, was, text, want in (('still open', ['a'], ['a', 'b'], parts, 0), ('not merged yet', ['a'], ['a'], None, 0), ('new list', ['a'], None, parts, 0),
                                       ('added', ['a', 'b'], ['a'], parts, 1), ('cured, left in', ['a'], ['a'], parts + '; lookcheck.own(c, s)', 1)):
        got = own_open_problems({'own': now}, {} if was is None else {'own': was}, lambda e, t=text: t)
        if len(got) != want:
            bad.append('own_open_problems, %s: %r' % (name, got))
    for name, fd, op, bs, want in cases:
        got = audit_open_problems(fd, op, bs)
        if len(got) != want:
            bad.append('audit open list rule "%s": %d failures, %d expected: %s' % (name, len(got), want, got))
    return bad


def rules_report(root=ROOT, base=None, engines=None, ci=None):
    """The whole enforcement check on a repository tree. `base` = the grandfather list to compare with, as a set (None:
    ask git). `ci` = fail when the base cannot be read (None: the CI environment variable is set).
    -> (problems, not-address markers)"""
    d = os.path.join(root, 'docs', 'sites')
    vocab = ST.vocabulary(d)
    kinds_of = ST.vocabulary_kinds(d)
    ex = _load_json(os.path.join(d, 'exemptions.json'), {})
    gf = _load_json(os.path.join(d, 'grandfathered.json'), {}).get('engines', [])
    engines = engine_modules(root) if engines is None else engines
    bad = exemption_problems(ex, root)
    used, markers, index = set(), [], own_index(root)
    tables = [f[:-5] for f in sorted(os.listdir(d)) if f.endswith('.json') and f[:-5] not in ST.RESERVED]
    for g in tables:
        if g not in engines:
            bad.append('docs/sites/%s.json: %s is not an engine of nexclash/engines.py' % (g, g))
            continue
        t = ST.load(g, d)
        bad += ['%s: %s' % (g, p) for p in t.problems(vocab, kinds_of)]
        bad += literal_problems(t, game_files(root, g, t, index), ex, used, markers)
    for i, e in enumerate(ex.get('literals', [])):
        game = next((g for g in tables if e.get('file', '').startswith(('nexclash/%s' % g, 'asm/%s' % g))), None)
        if i not in used:
            bad.append('stale exemption: %s %s matches nothing' % (e.get('file'), e.get('literal') or e.get('pattern')))
        elif game is None:
            bad.append('exemption %s is for a game without a sites table' % e.get('file'))
    exempt_engines = {e.get('engine') for e in ex.get('engines', [])}
    for e in sorted(exempt_engines):
        if e not in engines or e in tables or e in gf:
            bad.append('stale engine exemption: %s (not an engine, has a table, or is grandfathered)' % e)
    for g in gf:
        if g not in engines:
            bad.append('grandfathered.json: %s is not an engine (remove it)' % g)
        elif g in tables:
            bad.append('grandfathered.json: %s has a sites table now (remove it: the list only shrinks)' % g)
    for g in engines:
        if g not in tables and g not in gf and g not in exempt_engines:
            bad.append('engine %s has no docs/sites/%s.json: new engines use named sites (docs/SITES.md), or ask for an '
                       'engine exemption with a written reason' % (g, g))
    status, what = ('ok', set(base)) if isinstance(base, (set, frozenset)) else base_grandfathered(root)
    if status == 'ok' and set(gf) - what:
        bad.append('grandfathered.json: added since the merge base: %s (the list is shrink-only)' % ', '.join(sorted(set(gf) - what)))
    elif status == 'unreadable':
        ci = bool(os.environ.get('CI')) if ci is None else ci
        msg = 'the shrink-only grandfather list could not be compared with the merge base (%s)' % what
        if ci:
            bad.append(msg + ': CI needs the full history of origin/main')
        else:
            sys.stderr.write('*' * 70 + '\nWARNING sites: ' + msg + '.\nA name added to grandfathered.json would pass '
                             'here; CI fails in this case.\n' + '*' * 70 + '\n')
    return bad, markers


def rules_problems(root=ROOT, base=None, engines=None, ci=None):
    return rules_report(root, base, engines, ci)[0]


# ---------------------------------------------------------------- the command
def _snapshot(path):
    """.z80 / .sna / .szx through SkoolKit: .machine, the 64K view .memory and .memory.banks (RAM banks)."""
    from skoolkit.snapshot import Snapshot
    return Snapshot.get(path)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    usage = 'usage: python -m nexclash.sites list GAME | check GAME SNAPSHOT | equ GAME | rules | unclash GAME   [--dir TABLES_DIR]'
    where = ST.DIR
    if '--dir' in a and a.index('--dir') + 1 < len(a):
        i = a.index('--dir')
        where = a[i + 1]
        del a[i:i + 2]
    try:
        if a[:1] == ['rules'] and len(a) == 1:
            bad, marks = rules_report()
            print('\n'.join(bad) or 'sites rules: OK')
            for path, line, value, why in marks:
                print('not-address %s:%d 0x%X  %s' % (path, line, value, why))
            print('%d not-address tag(s)' % len(marks))
            return 3 if bad else 0
        if a[:1] == ['unclash'] and len(a) == 2:
            done = ST.unclash(os.path.dirname(os.path.dirname(os.path.abspath(where))), a[1])
            for n, new in done:
                print('%s -> %s' % (n, new))
            print('%s: %s' % (a[1], '%d name(s) changed: assemble again (python tools/asm2profile.py %s)' % (len(done), a[1]) if done
                              else 'no site name is the start of another: nothing changed'))
            return 0
        if a[:1] == ['list'] and len(a) == 2:
            t = ST.load_any(a[1], where)
            for n, s in t.sites.items():
                bank = s.get('bank')
                print('%-22s %s%-8s %-6s %s%s%s' % (n, '' if bank is None else '%s:' % bank, '0x%04X' % t.site(n),
                                                   s.get('kind', 'code'), s.get('bytes', ''),
                                                   ' mask ' + s['mask'] if s.get('mask') else '',
                                                   '  # ' + s['note'] if s.get('note') else ''))
            return 0
        if a[:1] == ['equ'] and len(a) == 2:
            sys.stdout.write(ST.load_any(a[1], where).equ_text())
            return 0
        if a[:1] == ['check'] and len(a) == 3:
            t = ST.load_any(a[1], where)
            diff = t.check(_snapshot(a[2]))
            for n, exp, got in diff:
                print('DIFFERS %-22s expected %s found %s' % (n, exp, got or '(unreadable)'))
            print('%s: %d of %d sites differ' % (a[1], len(diff), len(t.sites)) if diff else
                  '%s: footprint matches (%d sites)' % (a[1], len(t.sites)))
            sib = t.data.get('siblings')
            if sib and not diff:
                print('note: this table shares derived bytes with a sibling group (%s): a match means this game or one of them' % ', '.join(sib))
            # the table's own rules (vocabulary, one name the start of another): seconds here, minutes inside B1's check
            voc = where if os.path.exists(os.path.join(where, 'vocabulary.json')) else ST.DIR
            own = t.problems(ST.vocabulary(voc), ST.vocabulary_kinds(voc))
            clash = ST.name_clash([x.get('name', '') for x in t.data.get('sites', [])])
            own += ['site names %s and %s: one is the start of the other, which breaks the assembler defines (`%s` renames)'
                    % (clash + (ST.unclash_hint(a[1]),))] if clash else []
            built = os.path.exists(os.path.join(where, '..', 'records', a[1] + '.json'))      # a finished game keeps its names
            for p in own:
                print('TABLE %s%s' % (p, ' (a note: this game has its record)' if built else ''))
            return 3 if diff or own and not built else 0
    except FileNotFoundError as e:
        print('sites: %s' % e)
        return 1
    except (KeyError, ValueError) as e:
        print('sites: %s' % e)
        return 1
    print(usage)
    return 1


# ---------------------------------------------------------------- selfcheck: a made-up game, no game data
SYN_TABLE = {
    'game': 'Synthetic Test Game (made-up bytes)', 'machine': '128K', 'edition_of': None,
    'sites': [
        {'name': 'plotter.entry', 'addr': '0x8000', 'bytes': 'f3c5d5e5', 'note': 'made up'},
        {'name': 'plotter.exit', 'addr': '0x8040', 'bytes': 'e1d1c1fb', 'mask': 'ffffffff'},
        {'name': 'frame.wait', 'addr': '0x9000', 'bytes': '3a0000c9ffee0102', 'mask': 'ff0000ffffffffff', 'note': 'operand may vary'},
        {'name': 'copier.entry', 'addr': '0xC100', 'bank': 0, 'bytes': 'aabbccdd'},
        {'name': 'figure.size', 'kind': 'value', 'value': 9},
        {'name': 'local.hud_row', 'addr': '0xA000', 'bytes': '01020304'},
    ]}
SYN_ENGINE = '''"""synthetic engine"""
from nexclash import hwaddr, sitetable

T = sitetable.load('syn_game')


def apply(patch):
    patch.hook(T.site('plotter.entry'), 3)
    patch.copy(hwaddr.SCREEN, hwaddr.SCREEN_END)
    return T.site('figure.size') & 0xFFFF
'''
SYN_VERIFY = '''from nexclash import sitetable

def verify(patch):
    return sitetable.load('syn_game').site('plotter.exit')
'''
SYN_ASM = '''; synthetic hooks
        ORG SITE_PLOTTER_ENTRY
        ld hl,HW_SCREEN        ; the screen
        ld bc,HW_PORT_PAGING_7FFD
        jp SITE_PLOTTER_EXIT
'''


def _tree(root, table=None, files=None, ex=None, gf=None, vocab=None):
    d = os.path.join(root, 'docs', 'sites')
    os.makedirs(d, exist_ok=True)
    os.makedirs(os.path.join(root, 'nexclash'), exist_ok=True)
    os.makedirs(os.path.join(root, 'asm'), exist_ok=True)
    put = lambda p, text: open(os.path.join(root, p), 'w', encoding='utf-8', newline='').write(text)
    put('nexclash/engines.py', "ENGINES = [\n    ('syn_game', 'is_syn_game', None),\n    ('old_game', 'is_old_game', None),\n]\n")
    shutil.copy(os.path.join(ST.DIR, 'vocabulary.json'), os.path.join(d, 'vocabulary.json'))
    json.dump(table or SYN_TABLE, open(os.path.join(d, 'syn_game.json'), 'w'))
    json.dump(ex or {'literals': [], 'engines': []}, open(os.path.join(d, 'exemptions.json'), 'w'))
    json.dump({'engines': ['old_game'] if gf is None else gf}, open(os.path.join(d, 'grandfathered.json'), 'w'))
    f = {'nexclash/syn_game.py': SYN_ENGINE, 'nexclash/syn_game_verify.py': SYN_VERIFY, 'asm/syn_game_hooks.asm': SYN_ASM,
         'nexclash/old_game.py': 'X = 1\n'}
    f.update(files or {})
    for p, text in f.items():
        put(p, text)


class _Snap:
    def __init__(self, machine='128K'):
        self.machine = machine
        self.memory = bytearray(0x10000)
        self.banks = [bytearray(0x4000) for _ in range(8)]

    def put(self, addr, data, bank=None):
        if bank is None:
            self.memory[addr:addr + len(data)] = data
        else:
            self.banks[bank][addr & 0x3FFF:(addr & 0x3FFF) + len(data)] = data
        return self


def _good_snap():
    s = _Snap()
    s.put(0x8000, bytes.fromhex('f3c5d5e5')).put(0x8040, bytes.fromhex('e1d1c1fb')).put(0x9000, bytes.fromhex('3a1234c9ffee0102'))
    s.put(0xC100, bytes.fromhex('aabbccdd'), bank=0).put(0xA000, bytes.fromhex('01020304'))
    return s


def selfcheck():
    """Planted faults for every failure mode, on a made-up game in a temp tree. -> failures (empty = OK)."""
    bad = []

    def expect(what, got, want_sub):
        if want_sub is None:
            if got:
                bad.append('sites: %s: unexpected %s' % (what, got[:2]))
        elif not any(want_sub in g for g in got):
            bad.append('sites: %s: not reported (%r) in %s' % (what, want_sub, got[:3]))

    def run(**kw):
        with tempfile.TemporaryDirectory() as tmp:
            _tree(tmp, **kw)
            return rules_problems(tmp, base={'old_game'})

    expect('the clean synthetic game', run(), None)
    expect('a literal in the engine', run(files={'nexclash/syn_game.py': SYN_ENGINE + '\nX = 0x8123\n'}), 'literal 0x8123')
    expect('a decimal literal', run(files={'nexclash/syn_game.py': SYN_ENGINE + '\nX = 33000\n'}), 'literal 0x80E8')
    expect('a literal in the verify module', run(files={'nexclash/syn_game_verify.py': SYN_VERIFY + 'Y = 0xC000\n'}), 'syn_game_verify.py:5')
    expect('a hardware literal', run(files={'nexclash/syn_game.py': SYN_ENGINE + '\nP = 0x243B\n'}), 'hwaddr.PORT_NEXT_REG_SELECT')
    expect('the screen as a literal', run(files={'nexclash/syn_game.py': SYN_ENGINE + '\nS = 0x4000\n'}), 'hwaddr.SCREEN')
    expect('a literal in the hook asm', run(files={'asm/syn_game_hooks.asm': SYN_ASM + '        ld de,0x9ABC\n'}), 'syn_game_hooks.asm:6')
    expect('a $hex literal in the hook asm', run(files={'asm/syn_game_hooks.asm': SYN_ASM + '        ld de,$9ABC\n'}), 'literal 0x9ABC')
    expect('an h-suffix literal in the hook asm', run(files={'asm/syn_game_hooks.asm': SYN_ASM + '        ld de,9ABCh\n'}), 'literal 0x9ABC')
    expect('a literal in an asm comment is fine', run(files={'asm/syn_game_hooks.asm': SYN_ASM + '        nop ; 0x9ABC\n'}), None)
    expect('0xFFFF as a mask is fine', run(files={'nexclash/syn_game.py': SYN_ENGINE + '\nM = 0xFFFF\n'}), None)
    expect('a site() name not in the table', run(files={'nexclash/syn_game.py': SYN_ENGINE + "\nZ = T.site('plotter.nope')\n"}), "site('plotter.nope')")
    with tempfile.TemporaryDirectory() as tmp:     # a second part of the game with its own table: its files are not the first part's
        _tree(tmp, files={'asm/syn_game_ii_hooks.asm': 'x', 'nexclash/syn_game_ii.py': 'x'})
        own = lambda: set(game_files(tmp, 'syn_game', ST.load('syn_game', os.path.join(tmp, 'docs', 'sites'))))      # noqa: E731
        got = [own()]
        json.dump(SYN_TABLE, open(os.path.join(tmp, 'docs', 'sites', 'syn_game_ii.json'), 'w'))
        got.append(own())
        if not {'asm/syn_game_ii_hooks.asm', 'nexclash/syn_game_ii.py'} <= got[0] or [f for f in got[1] if '_ii' in f] or 'nexclash/syn_game_verify.py' not in got[1]:
            bad.append('sites: the files of a game whose name begins like another one: %s' % got)
    expect('an asm name not exported', run(files={'asm/syn_game_hooks.asm': SYN_ASM + '        jp SITE_PLOTTER_NOPE\n'}), 'SITE_PLOTTER_NOPE')
    bad_table = json.loads(json.dumps(SYN_TABLE))
    bad_table['sites'].append({'name': 'sprite.thing', 'addr': 0x8100, 'bytes': '00'})
    expect('a name neither standard nor local', run(table=bad_table), 'neither a standard name')
    dup = json.loads(json.dumps(SYN_TABLE))
    dup['sites'].append(dict(dup['sites'][0]))
    expect('a name twice', run(table=dup), 'name twice')
    nob = json.loads(json.dumps(SYN_TABLE))
    nob['sites'].append({'name': 'local.nobytes', 'addr': 0x8200})
    expect('a code site without bytes', run(table=nob), 'bytes missing')
    ex_ok = {'literals': [{'file': 'nexclash/syn_game.py', 'literal': '0x8123', 'why': 'a hardware mirror the table cannot name'}], 'engines': []}
    plant = {'nexclash/syn_game.py': SYN_ENGINE + '\nX = 0x8123\n'}
    expect('a justified exemption passes', run(files=plant, ex=ex_ok), None)
    pat = {'literals': [{'file': 'nexclash/syn_game.py', 'pattern': r'^X = 0x81', 'why': 'a pattern with a written reason'}], 'engines': []}
    expect('a justified pattern exemption passes', run(files=plant, ex=pat), None)
    ex_nowhy = {'literals': [{'file': 'nexclash/syn_game.py', 'literal': '0x8123', 'why': ''}], 'engines': []}
    expect('an exemption without a reason', run(files=plant, ex=ex_nowhy), 'no written justification')
    expect('a stale exemption', run(ex=ex_ok), 'stale exemption')
    expect('a new engine without a table', run(gf=[]), 'engine old_game has no docs/sites')
    expect('an engine exemption passes', run(gf=[], ex={'literals': [], 'engines': [{'engine': 'old_game', 'files': ['nexclash/old_game.py'], 'why': 'a hand-made tape loader, no snapshot'}]}), None)
    expect('a stale engine exemption', run(ex={'literals': [], 'engines': [{'engine': 'syn_game', 'files': ['nexclash/syn_game.py'], 'why': 'this one has a table now'}]}), 'stale engine exemption')
    expect('a grandfathered game with a table', run(gf=['old_game', 'syn_game']), 'has a sites table now')
    expect('a grandfather entry that is no engine', run(gf=['old_game', 'ghost']), 'is not an engine')
    with tempfile.TemporaryDirectory() as tmp:
        _tree(tmp)
        expect('a game added to the grandfather list', rules_problems(tmp, base=set()), 'added since the merge base')
    # dependency tracking (records.sites_data / deps): a game with a table depends on it and on the vocabulary; a game
    # without one is unchanged; editing the table changes the hashes a stamp compares (the game is due)
    from . import records as R
    with tempfile.TemporaryDirectory() as tmp:
        _tree(tmp)
        rec = {'modules': ['syn_game']}
        want = ['docs/sites/syn_game.json', 'docs/sites/vocabulary.json']
        if R.sites_data(rec, tmp) != want:
            bad.append('sites: record deps of a game with a table: %s' % R.sites_data(rec, tmp))
        if R.sites_data({'modules': ['old_game']}, tmp):
            bad.append('sites: a game without a table got site dependencies')
        before = R.hashes(want, tmp)
        p = os.path.join(tmp, 'docs', 'sites', 'syn_game.json')
        open(p, 'a').write(' ')
        if R.changed(before, R.hashes(want, tmp)) != ['docs/sites/syn_game.json']:
            bad.append('sites: editing the table did not change the dependency hashes of its game')
    gf = set(_load_json(os.path.join(ST.DIR, 'grandfathered.json'), {}).get('engines', []))
    if any(R.sites_data(r) for r in R.all_records() if set(r['modules']) & gf):   # the engines older than the rule:
        bad.append('sites: a grandfathered engine\'s record has site dependencies')    # their records unchanged
    # the table API and the footprint test
    t = ST.Table(SYN_TABLE)
    expect('the synthetic table is valid', t.problems(ST.vocabulary()), None)
    if t.site('plotter.entry') != 0x8000 or t.site('figure.size') != 9 or t.bank('copier.entry') != 0:
        bad.append('sites: site() / bank() gave the wrong values')
    expect('a matching snapshot', t.check(_good_snap()), None)
    if not t.accepts(_good_snap()):
        bad.append('sites: accepts() refused a matching snapshot')
    s2 = _good_snap().put(0x8001, b'\x00')
    got = t.check(s2)
    if [g[0] for g in got] != ['plotter.entry'] or t.accepts(s2):
        bad.append('sites: a changed byte gave %s' % got)
    s3 = _good_snap().put(0x9001, b'\x77')          # inside the mask
    expect('a byte under the mask may vary', t.check(s3), None)
    expect('a byte in a banked site', t.check(_good_snap().put(0xC101, b'\x00', bank=0)), 'copier.entry')
    class _Mem(bytearray):                          # SkoolKit style: banks live on .memory, none on the snapshot
        pass

    class _SkSnap:
        machine = '128K'
        def __init__(self, src, change=None):
            self.memory = _Mem(src.memory)
            self.memory.banks = [bytearray(b) for b in src.banks]
            if change:
                self.memory.banks[0][change] ^= 0xFF
    expect('a banked site read through memory.banks', t.check(_SkSnap(_good_snap())), None)
    expect('a changed byte in a bank, memory.banks layout', t.check(_SkSnap(_good_snap(), 0x101)), 'copier.entry')
    expect('the bank, not the paged 0xC000, is read', t.check(_good_snap().put(0xC100, b'\x00\x00\x00')), None)
    expect('the wrong machine type', t.check(_Snap('48K')), 'machine')
    eq = t.equates()
    if eq.get('SITE_PLOTTER_ENTRY') != 0x8000 or eq.get('SITE_COPIER_ENTRY_BANK') != 0 or eq.get('HW_SCREEN') != 0x4000 \
            or 'SITE_LOCAL_HUD_ROW' not in eq or 'SITE_FIGURE_SIZE' not in eq or 'SITE_PLOTTER_ENTRY=0x8000' not in t.defines():
        bad.append('sites: the assembler names are wrong: %s' % sorted(eq)[:6])
    # the command, on a synthetic table in a temp tree
    with tempfile.TemporaryDirectory() as tmp:
        try:
            _tree(tmp)
            dd = ['--dir', os.path.join(tmp, 'docs', 'sites')]
            from io import StringIO
            global _snapshot
            real = _snapshot
            try:
                for argv, code, snap in (([], 1, None), (['list'], 1, None), (['list', 'syn_game'], 0, None),
                                         (['equ', 'syn_game'], 0, None), (['list', 'nope'], 1, None),
                                         (['check', 'syn_game', 'x.z80'], 0, _good_snap()),
                                         (['check', 'syn_game', 'x.z80'], 3, _good_snap().put(0x8001, b'\x00'))):
                    _snapshot = lambda path, snap=snap: snap
                    out, sys.stdout = sys.stdout, StringIO()
                    try:
                        rc = main(argv + dd)
                        text = sys.stdout.getvalue()
                    finally:
                        sys.stdout = out
                    if rc != code or (code == 3 and 'plotter.entry' not in text):
                        bad.append('sites: command %s gave %d, wanted %d' % (argv, rc, code))
            finally:
                _snapshot = real
        finally:
            pass
    # ---- 1: weak tables and machine types
    def clone(**kw):
        d = json.loads(json.dumps(SYN_TABLE))
        d.update(kw)
        return d
    zero = clone()
    for s in zero['sites']:
        if 'bytes' in s:
            s['mask'] = '00' * (len(s['bytes']) // 2)
    zt = ST.Table(zero)
    expect('all-zero masks in problems()', zt.problems(ST.vocabulary(), ST.vocabulary_kinds()), 'compared bytes')
    if zt.accepts(_good_snap()) or zt.accepts(_Snap()):
        bad.append('sites: a table with all-zero masks accepted a snapshot')
    expect('a short site', ST.Table(clone(sites=[{'name': 'local.a', 'addr': 0x8000, 'bytes': 'f3c5', 'bank': None}] + SYN_TABLE['sites'])).problems(
        ST.vocabulary(), ST.vocabulary_kinds()), 'only 2 compared bytes')
    nom = ST.Table(clone(machine=None))
    expect('a table without machine', nom.problems(ST.vocabulary(), ST.vocabulary_kinds()), 'machine None')
    if nom.accepts(_good_snap()):
        bad.append('sites: a table without machine accepted a snapshot')

    class _NoMachine:
        memory = _good_snap().memory
        banks = _good_snap().banks
    if ST.Table(SYN_TABLE).accepts(_NoMachine()):
        bad.append('sites: a snapshot without machine was accepted')
    # ---- 2: kinds, banks
    voc, kin = ST.vocabulary(), ST.vocabulary_kinds()
    expect('a wrong kind for a standard name', ST.Table(clone(sites=[{'name': 'figure.size', 'kind': 'code', 'addr': 0x8000, 'bytes': 'f3c5d5e5'}])).problems(voc, kin), 'the vocabulary allows')
    expect('bank given as text', ST.Table(clone(sites=[{'name': 'local.b', 'addr': 0xC000, 'bank': 'x', 'bytes': 'f3c5d5e5'}])).problems(voc, kin), 'bank')
    expect('a 128K site at 0xC000 without a bank', ST.Table(clone(sites=[{'name': 'local.b', 'addr': 0xC000, 'bytes': 'f3c5d5e5'}])).problems(voc, kin), 'needs its bank')
    expect('a bank on a 48K table', ST.Table(clone(machine='48K')).problems(voc, kin), 'a 48K table has no banks')
    # ---- 3: the shrink-only list when the base cannot be read
    import contextlib
    import io
    with tempfile.TemporaryDirectory() as tmp:
        _tree(tmp)
        expect('an unreadable base fails under CI', rules_report(tmp, base=None, ci=True)[0], 'could not be compared')
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            got = rules_report(tmp, base=None, ci=False)[0]
        expect('an unreadable base only warns locally', got, None)
        if 'WARNING' not in err.getvalue():
            bad.append('sites: no loud warning for an unreadable base')
    # ---- 4: exemptions
    def why(text, **kw):
        e = {'file': 'nexclash/syn_game.py', 'literal': '0x8123', 'why': text}
        e.update(kw)
        return {'literals': [e], 'engines': []}
    plant = {'nexclash/syn_game.py': SYN_ENGINE + '\nX = 0x8123\n'}
    for what, ex, sub in (('a match-everything pattern', why('a reason of real words', pattern='.*', literal=None), 'too broad'),
                          ('a .+ pattern', why('a reason of real words', pattern='.+', literal=None), 'too broad'),
                          ('a one-character pattern', why('a reason of real words', pattern='X', literal=None), 'fewer than 3'),
                          ('a filler reason', why('xxxxxxxxxxxx'), 'no written justification'),
                          ('a two-word reason', why('because needed'), 'no written justification'),
                          ('an engine exemption without files', {'literals': [], 'engines': [{'engine': 'old_game', 'why': 'a hand-made tape loader'}]}, 'list what is exempt')):
        expect(what, run(files=plant, ex=ex, gf=[] if 'engine' in what else None), sub)
    wide = SYN_ENGINE + '\nA = 0x8123\nB = 0x8124\nC = 0x8125\n'
    expect('a pattern that matches every literal of the file', run(files={'nexclash/syn_game.py': wide},
           ex={'literals': [{'file': 'nexclash/syn_game.py', 'pattern': r'= 0x81', 'why': 'all of them are sizes'}], 'engines': []}), 'matches every literal')
    # ---- 5: the whole set of the game's files, more literal forms
    expect('another module of the game', run(files={'nexclash/syn_game_art.py': 'Q = 0xA123\n'}), 'syn_game_art.py:1')
    expect('another asm file of the game', run(files={'asm/syn_game_extra.asm': '        ld hl,0xA123\n'}), 'syn_game_extra.asm:1')
    for form in ('0b1010000100100011', '%1010000100100011', '1010000100100011b', '120443q', '$A123', '0A123h'):
        expect('asm literal form %s' % form, run(files={'asm/syn_game_hooks.asm': SYN_ASM + '        ld hl,%s\n' % form}), 'literal 0xA123')
    with tempfile.TemporaryDirectory() as tmp:
        _tree(tmp, files={'nexclash/syn_helper.py': 'Z = 0xA123\n'})
        os.makedirs(os.path.join(tmp, 'docs', 'records'))
        json.dump({'modules': ['syn_game', 'syn_helper'], 'own_modules': ['syn_game'], 'data': []}, open(os.path.join(tmp, 'docs', 'records', 'syn.json'), 'w'))
        expect('a module named in the record', rules_problems(tmp, base={'old_game'}), 'syn_helper.py:1')
    # ---- 6: the not-address tag
    tagged = SYN_ENGINE + '\nFILL = 0x5555  # not-address: pattern fill byte pair\n'
    got, marks = None, []
    with tempfile.TemporaryDirectory() as tmp:
        _tree(tmp, files={'nexclash/syn_game.py': tagged, 'asm/syn_game_hooks.asm': SYN_ASM + '        ld bc,6144 ; not-address: size of the screen bitmap\n'})
        got, marks = rules_report(tmp, base={'old_game'})
    expect('tagged sizes pass', got, None)
    if len(marks) != 2:
        bad.append('sites: the not-address tags were not counted: %s' % marks)
    expect('a tag without a reason fails', run(files={'nexclash/syn_game.py': SYN_ENGINE + '\nFILL = 0x5555  # not-address:\n'}), 'without a reason')
    expect('a one-word tag fails', run(files={'nexclash/syn_game.py': SYN_ENGINE + '\nFILL = 0x5555  # not-address: size\n'}), 'without a reason')
    expect('an untagged size fails', run(files={'nexclash/syn_game.py': SYN_ENGINE + '\nFILL = 0x5555\n'}), 'literal 0x5555')
    # ---- 8: `check` states the table rules B1 would refuse later
    keep = globals()['_snapshot']
    globals()['_snapshot'] = lambda p: _good_snap()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, 'sites'))
            twice = [{'name': 'local.hud', 'addr': '0xA000', 'bytes': '01020304'}, {'name': 'local.hud_row', 'addr': '0xA000', 'bytes': '01020304'},
                     {'name': 'figure.size', 'kind': 'code', 'addr': '0xA000', 'bytes': '01020304'}]
            json.dump(clone(sites=twice), open(os.path.join(tmp, 'sites', 'zed.json'), 'w'))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(['check', 'zed', 'x', '--dir', os.path.join(tmp, 'sites')])
            if code != 3 or 'one is the start' not in out.getvalue() or 'the vocabulary allows' not in out.getvalue():
                bad.append('sites check is silent about the table rules: %s %s' % (code, out.getvalue()))
    finally:
        globals()['_snapshot'] = keep
    # ---- unclash: a name that starts another is renamed everywhere in the game's own files, a neighbour's files are left
    with tempfile.TemporaryDirectory() as tmp:
        files = {'docs/sites/zed.json': '{"sites": [{"name": "local.go"}, {"name": "local.go0"}, {"name": "local.go.off"}]}',
                 'asm/zed_hooks.asm': ' call SITE_LOCAL_GO\n call SITE_LOCAL_GO_OFF\n',
                 'nexclash/zed.py': "a = s('local.go')\nb = s('local.go.off')\n", 'nexclash/zed_x.py': "c = s('local.go')\n",
                 'docs/sites/zed_ii.json': '{"sites": []}', 'nexclash/zed_ii.py': "d = s('local.go')\n"}
        for f, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(tmp, f)), exist_ok=True)
            with open(os.path.join(tmp, f), 'w', encoding='utf-8') as fh:
                fh.write(text)

        def read(f):
            with open(os.path.join(tmp, f), encoding='utf-8') as fh:
                return fh.read()
        clashed = ST.name_clash(['local.go', 'local.go0', 'local.go.off'])        # planted: the two are not neighbours
        first, again = ST.unclash(tmp, 'zed'), ST.unclash(tmp, 'zed')
        ok = (clashed and first == [('local.go', 'local.go.on')] and again == []
              and 'SITE_LOCAL_GO_ON\n call SITE_LOCAL_GO_OFF' in read('asm/zed_hooks.asm')
              and "s('local.go.on')" in read('nexclash/zed.py') and 'local.go.off' in read('nexclash/zed.py')
              and "s('local.go.on')" in read('nexclash/zed_x.py') and read('nexclash/zed_ii.py') == files['nexclash/zed_ii.py'])
        ok = ok and ST.name_clash(['local.go', 'local.go0', 'local.go.off'], neighbours=True) is None   # finished games: as before
        if not ok:
            bad.append('sites unclash: %r %r %r' % (clashed, first, again))
    # ---- 7: the template for new engines (tools/templates/named_sites) stays valid and literal-free
    tdir = os.path.join(ROOT, 'tools', 'templates', 'named_sites')
    if os.path.isdir(tdir):
        tt = ST.Table(_load_json(os.path.join(tdir, 'sites.json'), {}))
        bad += ['sites: template table: ' + p for p in tt.problems()]
        for f, scan, asm in (('engine.py', scan_python, False), ('hooks.asm', scan_asm, True)):
            with open(os.path.join(tdir, f), encoding='utf-8') as fh:
                text = fh.read()
            for ln, v, src in scan(text):
                if not _marker(src, asm):
                    bad.append('sites: template %s:%d holds the literal 0x%X' % (f, ln, v))
    return bad


if __name__ == '__main__':
    sys.exit(main())
