"""Sites tables: the command, the enforcement check and its planted-fault selfchecks (docs/SITES.md).

    python -m nexclash.sites list GAME             the table: name, bank:address, bytes, mask, note
    python -m nexclash.sites check GAME SNAPSHOT   footprint: exit 0 all sites match, 3 differing sites listed, 1 usage / error
    python -m nexclash.sites equ GAME              the table as EQU lines (the hook assembly include)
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


_ASM_NUM = re.compile(r"(?<![\w.$])(?:0[xX]([0-9A-Fa-f]+)|\$([0-9A-Fa-f]+)|#([0-9A-Fa-f]{2,})|([0-9][0-9A-Fa-f]*)[hH]|(\d{4,}))(?![\w.])")


def scan_asm(text):
    """-> [(line, value, source line)] for sjasmplus source: comments and string / character literals are skipped."""
    out = []
    for i, raw in enumerate(text.splitlines(), 1):
        code = re.sub(r'"[^"]*"|\'[^\']*\'', '""', raw)
        code = code.split(';', 1)[0]
        if code.lstrip().startswith('//'):
            continue
        for m in _ASM_NUM.finditer(code):
            hexs = m.group(1) or m.group(2) or m.group(3) or m.group(4)
            v = int(hexs, 16) if hexs else int(m.group(5))
            if _flag(v):
                out.append((i, v, raw.strip()))
    return out


# ---------------------------------------------------------------- the check
def _load_json(path, default):
    return json.load(open(path, encoding='utf-8')) if os.path.exists(path) else default


def _parse_lit(s):
    try:
        return int(str(s).replace('$', '0x'), 0)
    except ValueError:
        return None


def exemption_problems(ex):
    """-> problems of the exemption list itself (reasons)."""
    bad = []
    for e in ex.get('literals', []):
        if not e.get('file') or not (e.get('literal') or e.get('pattern')):
            bad.append('exemption %r: needs file and literal or pattern' % e)
        elif len((e.get('why') or '').strip()) < MIN_WHY:
            bad.append('exemption %s %s: no written justification (why)' % (e.get('file'), e.get('literal') or e.get('pattern')))
    for e in ex.get('engines', []):
        if not e.get('engine') or len((e.get('why') or '').strip()) < MIN_WHY:
            bad.append('engine exemption %r: needs engine and a written justification (why)' % e)
    return bad


def literal_problems(table, files, ex, used):
    """files {repo path: text}; ex = exemptions dict; used = set the exemptions that matched are added to (as ids).
    -> problems."""
    bad = []
    names = set(table.sites)
    for path, text in sorted(files.items()):
        asm = path.endswith('.asm')
        try:
            hits = scan_asm(text) if asm else scan_python(text)
        except SyntaxError as e:
            bad.append('%s: not parseable (%s)' % (path, e))
            continue
        for line, value, src in hits:
            ok = False
            for i, e in enumerate(ex.get('literals', [])):
                if e.get('file') != path:
                    continue
                if (e.get('literal') and _parse_lit(e['literal']) == value) or \
                        (e.get('pattern') and re.search(e['pattern'], src)):
                    used.add(i)
                    ok = True
            if not ok:
                hw = _hw_values().get(value)
                bad.append('%s:%d: literal 0x%X in game code: %s  [%s]' % (
                    path, line, value, src[:70],
                    'hardware: use hwaddr.%s / HW_%s' % (hw, hw) if hw else 'take it from the sites table: site() / SITE_*'))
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
    src = open(os.path.join(root, 'nexclash', 'engines.py'), encoding='utf-8').read()
    return sorted(set(re.findall(r"^\s*\('(\w+)',\s*'is_", src, re.M)))


def game_files(root, engine, table):
    cand = ['nexclash/%s.py' % engine, 'nexclash/%s_verify.py' % engine, 'asm/%s_hooks.asm' % engine] + list(table.data.get('files', []))
    return {p: open(os.path.join(root, p), encoding='utf-8').read() for p in cand if os.path.exists(os.path.join(root, p))}


def base_grandfathered(root):
    """The grandfather list at the merge base with origin/main, or None when git or the ref is not there."""
    try:
        base = subprocess.run(['git', 'merge-base', 'HEAD', 'origin/main'], cwd=root, capture_output=True, text=True, timeout=30)
        if base.returncode:
            return None
        shown = subprocess.run(['git', 'show', base.stdout.strip() + ':docs/sites/grandfathered.json'], cwd=root,
                               capture_output=True, text=True, timeout=30)
        return set(json.loads(shown.stdout)['engines']) if shown.returncode == 0 else None     # not there yet: this change introduces it
    except (OSError, ValueError, subprocess.SubprocessError, KeyError):
        return None


def rules_problems(root=ROOT, base=None, engines=None):
    """The whole enforcement check on a repository tree. `base` = the grandfather list to compare with (None:
    ask git; no git: the comparison is skipped). -> problems (empty = OK)."""
    d = os.path.join(root, 'docs', 'sites')
    vocab = ST.vocabulary(d)
    ex = _load_json(os.path.join(d, 'exemptions.json'), {})
    gf = _load_json(os.path.join(d, 'grandfathered.json'), {}).get('engines', [])
    engines = engine_modules(root) if engines is None else engines
    bad = exemption_problems(ex)
    used = set()
    tables = [f[:-5] for f in sorted(os.listdir(d)) if f.endswith('.json') and f[:-5] not in ST.RESERVED]
    for g in tables:
        if g not in engines:
            bad.append('docs/sites/%s.json: %s is not an engine of nexclash/engines.py' % (g, g))
            continue
        t = ST.load(g, d)
        bad += ['%s: %s' % (g, p) for p in t.problems(vocab)]
        bad += literal_problems(t, game_files(root, g, t), ex, used)
    for i, e in enumerate(ex.get('literals', [])):
        game = next((g for g in tables if e.get('file', '').startswith(('nexclash/%s' % g, 'asm/%s_' % g))), None)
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
    if base is None:
        base = base_grandfathered(root)
    if base is not None and set(gf) - base:
        bad.append('grandfathered.json: added since the merge base: %s (the list is shrink-only)' % ', '.join(sorted(set(gf) - base)))
    return bad


# ---------------------------------------------------------------- the command
def _snapshot(path):
    """.z80 / .sna / .szx through SkoolKit: .machine, the 64K view .memory and .memory.banks (RAM banks)."""
    from skoolkit.snapshot import Snapshot
    return Snapshot.get(path)


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    usage = 'usage: python -m nexclash.sites list GAME | check GAME SNAPSHOT | equ GAME | rules   [--dir TABLES_DIR]'
    where = ST.DIR
    if '--dir' in a and a.index('--dir') + 1 < len(a):
        i = a.index('--dir')
        where = a[i + 1]
        del a[i:i + 2]
    try:
        if a[:1] == ['rules'] and len(a) == 1:
            bad = rules_problems()
            print('\n'.join(bad) or 'sites rules: OK')
            return 3 if bad else 0
        if a[:1] == ['list'] and len(a) == 2:
            t = ST.load(a[1], where)
            for n, s in t.sites.items():
                bank = s.get('bank')
                print('%-22s %s%-8s %-6s %s%s%s' % (n, '' if bank is None else '%s:' % bank, '0x%04X' % t.site(n),
                                                   s.get('kind', 'code'), s.get('bytes', ''),
                                                   ' mask ' + s['mask'] if s.get('mask') else '',
                                                   '  # ' + s['note'] if s.get('note') else ''))
            return 0
        if a[:1] == ['equ'] and len(a) == 2:
            sys.stdout.write(ST.load(a[1], where).equ_text())
            return 0
        if a[:1] == ['check'] and len(a) == 3:
            t = ST.load(a[1], where)
            diff = t.check(_snapshot(a[2]))
            for n, exp, got in diff:
                print('DIFFERS %-22s expected %s found %s' % (n, exp, got or '(unreadable)'))
            print('%s: %d of %d sites differ' % (a[1], len(diff), len(t.sites)) if diff else
                  '%s: footprint matches (%d sites)' % (a[1], len(t.sites)))
            return 3 if diff else 0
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
        {'name': 'frame.wait', 'addr': '0x9000', 'bytes': '3a0000c9', 'mask': 'ff0000ff', 'note': 'operand may vary'},
        {'name': 'copier.entry', 'addr': '0xC100', 'bank': 0, 'bytes': 'aabbcc'},
        {'name': 'figure.size', 'kind': 'value', 'value': 9},
        {'name': 'local.hud_row', 'addr': '0xA000', 'bytes': '0102'},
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
    json.dump({'names': vocab or ST.vocabulary()}, open(os.path.join(d, 'vocabulary.json'), 'w'))
    json.dump(table or SYN_TABLE, open(os.path.join(d, 'syn_game.json'), 'w'))
    json.dump(ex or {'literals': [], 'engines': []}, open(os.path.join(d, 'exemptions.json'), 'w'))
    json.dump({'engines': ['old_game'] if gf is None else gf}, open(os.path.join(d, 'grandfathered.json'), 'w'))
    f = {'nexclash/syn_game.py': SYN_ENGINE, 'nexclash/syn_game_verify.py': SYN_VERIFY, 'asm/syn_game_hooks.asm': SYN_ASM}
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
    s.put(0x8000, bytes.fromhex('f3c5d5e5')).put(0x8040, bytes.fromhex('e1d1c1fb')).put(0x9000, bytes.fromhex('3a1234c9'))
    s.put(0xC100, bytes.fromhex('aabbcc'), bank=0).put(0xA000, bytes.fromhex('0102'))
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
    expect('an engine exemption passes', run(gf=[], ex={'literals': [], 'engines': [{'engine': 'old_game', 'why': 'a hand-made tape loader, no snapshot'}]}), None)
    expect('a stale engine exemption', run(ex={'literals': [], 'engines': [{'engine': 'syn_game', 'why': 'this one has a table now'}]}), 'stale engine exemption')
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
    if any(R.sites_data(r) for r in R.all_records()):       # no game has a table yet: every existing record unchanged
        bad.append('sites: an existing record has site dependencies')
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
    return bad


if __name__ == '__main__':
    sys.exit(main())
