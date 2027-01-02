"""Assemble an engine's hook source and write (or check) the hook hex in its profile.

    python tools/asm2profile.py commando              reassemble, update docs/profiles/commando.json
    python tools/asm2profile.py --check --all         reassemble every engine, compare, write nothing
    python tools/asm2profile.py commando --add-sym show.lk   also export that symbol (needed ONCE per new
                                                              label the engine reads: hooks.syms keeps its own
                                                              key set, a new label is not exported by itself)

Works for every profile with a "hooks" section that names its source ("source": asm/<x>.asm):
- the pinned sjasmplus (tools/sjasmplus/pin.json) assembles it with --zxnext in a temp dir;
- every SAVEBIN "<prefix>_<key>.bin" output becomes hooks[<key>] (hex, in the case the profile
  already uses; new blocks upper-case);
- hooks["syms"] keeps its own key set (plus --add-sym) and is refreshed from the symbol file,
  in the profile's existing format ("0x3600" or "3600");
- hooks["assembled_with"] records the assembler version;
- hooks["sites"] = "<game>" passes the sites table of docs/sites/<game>.json as SITE_* / HW_* EQU names (docs/SITES.md).
Nothing else in the profile is touched. --check exits 1 on any difference (bytes, sizes,
symbols, a missing/extra block) - the test for an assembler upgrade and for a stale profile.
"""
import argparse
import ast
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'sjasmplus'))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import sjasm  # noqa: E402
from nexclash import sitetable  # noqa: E402

PROFILES = os.path.join(ROOT, 'docs', 'profiles')
SAVEBIN = re.compile(r'^\s*SAVEBIN\s+"([^"]+)"', re.M | re.I)
SYM = re.compile(r'^([A-Za-z_][\w.]*):\s+EQU\s+0x([0-9A-Fa-f]+)')


def hook_profiles():
    out = []
    for p in sorted(glob.glob(os.path.join(PROFILES, '*.json'))):
        try:
            d = json.load(open(p))
        except ValueError:
            continue
        if isinstance(d, dict) and isinstance(d.get('hooks'), dict) and d['hooks'].get('source'):
            out.append(os.path.splitext(os.path.basename(p))[0])
    return out


def block_name(filename, name=None, have=()):
    """SAVEBIN file name -> its block's key: minus '<name>_' (the profile's name, which may hold '_') and '.bin', else
    minus '<prefix>_'. A block `have` (the profile) already holds under the second keeps it."""
    base = os.path.splitext(os.path.basename(filename))[0]
    key = base.split('_', 1)[1] if '_' in base else base
    return base[len(name) + 1:] if name and base.startswith(name + '_') and key not in have else key


def collected_elsewhere(src, profiles=PROFILES, root=ROOT):
    """The SAVEBIN names every profile's other sources write: a file included for its code is collected by its own profile."""
    out = set()
    for p in glob.glob(os.path.join(profiles, '*.json')):
        with open(p, encoding='utf-8') as f:
            text = f.read()
        if '"source"' not in text:
            continue
        try:
            d = json.loads(text)
        except ValueError:
            continue
        for k, h in d.items() if isinstance(d, dict) else ():
            if (k == 'hooks' or k.endswith('_hooks')) and isinstance(h, dict) and h.get('source'):
                own = os.path.join(root, h['source'])
                if os.path.isfile(own) and os.path.abspath(own) != os.path.abspath(src):
                    with open(own, encoding='utf-8', errors='replace') as f:
                        out.update(SAVEBIN.findall(f.read()))
    return out


def assemble(src, exe, defines=(), name=None, have=()):
    """-> ({key: bytes}, {symbol: value}). Keys: block_name()."""
    text = open(src).read()
    names = SAVEBIN.findall(text)
    if not names:
        raise RuntimeError('%s has no SAVEBIN' % src)
    with tempfile.TemporaryDirectory() as tmp:
        # forward slashes: sjasmplus warns on '\' in a file name (Windows paths; 2026-10-31)
        # A valued name (NAME=VALUE, every sites-table name) goes in as an EQU label, not a -D define: sjasmplus
        # replaces an underscore-delimited part of a longer name with a define (-DHW_SCREEN broke HW_SCREEN_SIZE),
        # and --syntax=s, which stops that, also stops macro arguments inside labels (name_0 in a MACRO). A151.
        # Bare names (flags for IFDEF) stay -D.
        flags = [d for d in defines if '=' not in str(d)]
        equs = [str(d).partition('=') for d in defines if '=' in str(d)]
        top = src.replace('\\', '/')
        if equs:
            top = 'nxc_top.asm'
            with open(os.path.join(tmp, top), 'w') as f:
                f.write(''.join('%s EQU %s\n' % (n, v) for n, _, v in equs))
                f.write('\tINCLUDE "%s"\n' % src.replace('\\', '/'))
        r = subprocess.run([exe, *['-D' + d for d in flags], '--zxnext', '--msg=war', '--sym=hooks.sym', top],
                           cwd=tmp, capture_output=True, text=True)
        msg = r.stdout + r.stderr
        if r.returncode or 'error' in msg.lower() or 'warning' in msg.lower():
            raise RuntimeError('sjasmplus %s:\n%s' % (src, msg.strip()))
        blocks = {}
        stray = sorted(set(f for f in os.listdir(tmp) if f.lower().endswith('.bin')) - set(names))
        if stray:
            others = collected_elsewhere(src)
            stray = [f for f in stray if f not in others]
        if stray:   # a SAVEBIN in an INCLUDEd file: assembled but not collected (R-Type, 2026-11-17)
            sys.stderr.write('asm2profile: WARNING %s wrote %s, not collected: only SAVEBIN lines in the '
                             'top file become blocks\n' % (os.path.basename(src), ', '.join(stray)))
        for n in names:
            key = block_name(n, name, have)
            if key in blocks:
                raise RuntimeError('%s: two SAVEBIN outputs map to key %r' % (src, key))
            blocks[key] = open(os.path.join(tmp, n), 'rb').read()
        syms = {}
        for line in open(os.path.join(tmp, 'hooks.sym')):
            m = SYM.match(line)
            if m:
                syms[m.group(1)] = int(m.group(2), 16)
    return blocks, syms


def run(name, exe, check, add_syms=()):
    path = os.path.join(PROFILES, name + '.json')
    text = open(path).read()
    prof = json.loads(text)
    said = None if check else engine_names_note(name)
    if said:
        print(said)
    sections = ['hooks'] + [k for k in prof if k.endswith('_hooks') and 'source' in prof[k]]
    results = [update_blocks(name if k == 'hooks' else name + '/' + k, prof[k], exe, check, add_syms)
               for k in sections]
    if not check:
        out = json.dumps(prof, indent=1)
        if out != text:
            # keep the file's own line ending: text mode on Windows wrote CRLF into LF profiles (2026-12-20)
            crlf = b'\r\n' in open(path, 'rb').read()
            open(path, 'w', newline='\r\n' if crlf else '\n').write(out)
    return all(results)


def site_name_warning(game, names):
    """What B1 will refuse, said at the first assembly (a game without a record) -> a line, or None."""
    clash = sitetable.name_clash(list(names))
    return clash and 'WARNING site names %s and %s: one is the start of the other (B1 refuses it). Rename: %s' % (
        clash + (sitetable.unclash_hint(game),))


def engine_names_note(name, sources=None, recorded=None, surveyed=None):
    """What the last check asks of a new engine, said at its first assembly, when it still costs nothing (seen: five engines finished and
    three stamped before it was asked) -> a line, or None: a profile a record names, a module with everything. sources: {file name: text}."""
    import doccheck
    if recorded is None:
        recorded = os.path.exists(os.path.join(ROOT, 'docs', 'records', name + '.json')) or not new_profile(name)
    if recorded:
        return None
    if sources is None:
        sources = {}
        for p in glob.glob(os.path.join(ROOT, 'nexclash', name + '.py')) + glob.glob(os.path.join(ROOT, 'nexclash', name + '_*.py')):
            with open(p, encoding='utf-8') as f:
                sources[os.path.basename(p)] = f.read()
    names, counted = set(), False
    for f, text in sources.items():
        try:
            if f == name + '.py':
                names = top_names(text)
            counted = counted or doccheck.calls_negatives(text)
        except SyntaxError:
            pass                                    # half written: asked again at the next assembly
    miss = doccheck.paint_missing(names)
    want = ['name %s (docs/ENGINE_CONTRACT.md; an engine without sprites: NO_SPRITES = True and scenery_map)' % ', '.join(miss)] if miss else []
    want += [] if counted else ['count its negative controls with runchecks.negatives (docs/ENGINE_TEMPLATES.md)']
    said = ['NOTE before the proof run nexclash/%s.py must %s' % (name, ', and '.join(want))] if want else []
    if not (os.path.exists(os.path.join(ROOT, 'docs', 'kb', 'games', name + '.json')) if surveyed is None else surveyed):
        said.append('NOTE docs/kb/games/%s.json is asked for at the end, and its survey takes minutes: start it now: `python -m nexclash.survey '
                    'GAME.z80 --rzx GAME.rzx -o DIR`, then `python -m nexclash.kb add DIR --game %s`' % (name, name))
    return '\n'.join(said) or None


def new_profile(name):
    """No record names this profile: it is a new engine's"""
    mark = 'docs/profiles/%s.json"' % name
    for p in glob.glob(os.path.join(ROOT, 'docs', 'records', '*.json')):
        with open(p, encoding='utf-8') as f:
            if mark in f.read():
                return False
    return True


def top_names(text):
    """The names a module's top level gives: its own and the imported ones"""
    out = set()
    for n in ast.parse(text).body:
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            out.add(n.name)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            out.update((a.asname or a.name).split('.')[0] for a in n.names)
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            for t in n.targets if isinstance(n, ast.Assign) else [n.target]:
                out.update(x.id for x in ast.walk(t) if isinstance(x, ast.Name))
    return out


def update_blocks(name, h, exe, check, add_syms):
    src = os.path.join(ROOT, h['source'])
    # "sites": "<game>" in the hooks section: the game's sites table (docs/sites) is passed as SITE_* / HW_* names (EQU)
    defs = list(h.get('defines', ())) + (sitetable.load(h['sites']).defines() if h.get('sites') else [])
    if h.get('sites') and not os.path.exists(os.path.join(ROOT, 'docs', 'records', h['sites'] + '.json')):
        said = site_name_warning(h['sites'], sitetable.load(h['sites']).sites)
        if said:
            print(said)
    blocks, syms = assemble(src, exe, defs, name.split('/')[0], h)
    problems = []
    for key, data in blocks.items():
        old = h.get(key)
        new = data.hex() if old and old == old.lower() and old != old.upper() else data.hex().upper()
        if old is None:
            problems.append('new block %s (%d bytes)' % (key, len(data)))
        elif old.lower() != new.lower():
            problems.append('block %s differs (%d -> %d bytes)' % (key, len(old) // 2, len(data)))
        h[key] = new
    for key in sorted(k for k in h if k not in blocks and k not in ('source', 'syms', 'assembled_with')
                      and isinstance(h[k], str) and re.fullmatch(r'[0-9A-Fa-f]*', h[k] or 'x')):
        problems.append('profile block %s has no SAVEBIN in the source' % key)
    old_syms = h.get('syms', {})
    fmt = '0x%04X' if any(str(v).lower().startswith('0x') for v in old_syms.values()) or not old_syms \
        else '%04X'
    new_syms = {}
    for k in sorted(set(old_syms) | set(add_syms)):
        if k not in syms:
            problems.append('symbol %s not in the source' % k)
            continue
        new_syms[k] = fmt % syms[k]
        if k in old_syms and int(str(old_syms[k]), 16) != syms[k]:
            problems.append('symbol %s %s -> %s' % (k, old_syms[k], new_syms[k]))
        elif k not in old_syms:
            problems.append('new symbol %s = %s' % (k, new_syms[k]))
    h['syms'] = new_syms
    if not check and not new_syms and syms:     # a new engine: the profile reads no label yet (blind build test, 2026-12)
        print('%-22s NOTE no symbol exported: hooks.syms keeps its own key set. Export each label the engine reads '
              'once with --add-sym NAME (repeatable); it is refreshed by itself afterwards.' % name)
    ver = 'sjasmplus ' + sjasm.PIN['version']
    if h.get('assembled_with') != ver:
        if not check:
            problems.append('assembled_with %s -> %s' % (h.get('assembled_with'), ver))
        h['assembled_with'] = ver
    if check:
        real = [p for p in problems if not p.startswith('assembled_with')]
        print('%-22s %s' % (name, 'IDENTICAL (%d blocks, %d symbols)' % (len(blocks), len(new_syms))
                             if not real else 'DIFFERS: ' + '; '.join(real)))
        return not real
    print('%-22s %s' % (name, 'written: ' + '; '.join(problems) if problems else 'unchanged'))
    return True


def selfcheck():
    """A151: names where one is a prefix of a longer one, and a MACRO that builds labels from its argument
    (name_0), both assembled with the pinned sjasmplus. Synthetic source; skipped (exit 0) with no sjasmplus."""
    named = [block_name('two_words_rom.bin', n, h) for n, h in (('two_words', ()), ('two_words', ('words_rom',)), (None, ()), ('other', ()))]
    if named != ['rom', 'words_rom', 'words_rom', 'words_rom']:
        print('asm2profile selfcheck: FAIL block keys %r' % named)
        return 1
    if 'unclash zed' not in (site_name_warning('zed', ['local.a', 'local.a.row']) or '') or site_name_warning('zed', ['local.a', 'local.ab']):
        print('asm2profile selfcheck: FAIL site name warning')
        return 1
    paint = 'from .paint import recolour, colour_identity\nRECOLOUR, COLOURS = {}, 1\ndef scenery_map(z): pass\n'
    count = 'from . import runchecks\ndef auto(): runchecks.negatives([], {})\n'
    for what, src, old, want in (('nothing yet', {}, False, ('RECOLOUR', 'NO_SPRITES', 'runchecks.negatives')),
                                 ('half written', {'zed.py': 'def ('}, False, ('RECOLOUR',)),
                                 ('all but the count', {'zed.py': paint}, False, ('runchecks.negatives',)),
                                 ('no sprites', {'zed.py': 'NO_SPRITES = True\n' + count}, False, ('name scenery_map (',)),
                                 ('the count in its verifier', {'zed.py': paint, 'zed_verify.py': count}, False, None), ('released', {}, True, None)):
        got = engine_names_note('zed', src, old, True)
        if bool(got) != bool(want) or any(w not in got for w in want or ()):
            print('asm2profile selfcheck: FAIL the names a new engine needs, %s: %r' % (what, got))
            return 1
    if 'kb add' not in (engine_names_note('zed', {'zed.py': paint + count}, False, False) or '') or engine_names_note('zed', {}, True, False):
        print('asm2profile selfcheck: FAIL the survey of a new game')
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        for f, text in (('a.asm', ' SAVEBIN "x_hooks.bin",0,1\n'), ('b.asm', ' INCLUDE "a.asm"\n INCLUDE "c.inc"\n SAVEBIN "x_paint.bin",0,1\n'),
                        ('p.json', '{"hooks": {"source": "a.asm"}, "paint_hooks": {"source": "b.asm"}}'), ('q.json', '{"source": 1}')):
            with open(os.path.join(tmp, f), 'w') as h:
                h.write(text)
        got = [sorted(collected_elsewhere(os.path.join(tmp, f), tmp, tmp)) for f in ('a.asm', 'b.asm')]
        if got != [['x_paint.bin'], ['x_hooks.bin']]:       # x_inc.bin of c.inc is in nobody's list: the warning stays
            print('asm2profile selfcheck: FAIL files collected elsewhere %r' % got)
            return 1
    flows = os.path.join(ROOT, '.github', 'workflows', 'checks.yml')
    if os.path.exists(flows):               # a stale profile passed every CI check: the build ships the profile's bytes, not the .asm's
        with open(flows, encoding='utf-8') as f:
            if 'python tools/asm2profile.py --check --all' not in f.read():
                print('asm2profile selfcheck: FAIL checks.yml does not check every hook profile (asm2profile.py --check --all)')
                return 1
    try:
        exe = sjasm.find()
    except sjasm.Missing:
        print('asm2profile selfcheck: SKIP (no pinned sjasmplus)')
        return 0
    src_text = ('\tDEVICE ZXSPECTRUMNEXT\n\tORG 0x8000\n'
                '\tMACRO two name,val\nname_0:\tdw val\nname_1:\tdw name_0\n\tENDM\n'
                'start:\tdw HW_SCREEN\n\tdw HW_SCREEN_SIZE\n\tdw SITE_A\n\tdw SITE_A_B\n'
                '\ttwo tbl,HW_SCREEN+1\n\tIFDEF FLAG\n\tdb 1\n\tENDIF\n'
                '\tSAVEBIN "t_code.bin",start,$-start\n\tSAVEBIN "two_words_rom.bin",start,2\n')
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 't.asm')
        with open(src, 'w') as f:
            f.write(src_text)
        blocks, syms = assemble(src, exe, ['FLAG', 'HW_SCREEN=0x4000', 'HW_SCREEN_SIZE=0x1B00',
                                           'SITE_A=0x1234', 'SITE_A_B=0x5678'], 'two_words')
    want = bytes.fromhex('0040001B34127856') + bytes.fromhex('0140') + bytes.fromhex('0880') + b'\x01'
    ok = sorted(blocks) == ['code', 'rom'] and blocks.get('code') == want and syms.get('tbl_0') == 0x8008 and syms.get('HW_SCREEN_SIZE') == 0x1B00
    print('asm2profile selfcheck: %s (%s)' % ('OK' if ok else 'FAIL', (blocks.get('code') or b'').hex()))
    return 0 if ok else 1


def main(argv=None):
    if argv is None and sys.argv[1:] == ['--selfcheck']:
        return selfcheck()
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('names', nargs='*', help='profile names (docs/profiles/<name>.json)')
    ap.add_argument('--all', action='store_true', help='every profile with hooks.source')
    ap.add_argument('--check', action='store_true', help='compare only; exit 1 on a difference')
    ap.add_argument('--add-sym', action='append', default=[], help='export this symbol too')
    a = ap.parse_args(argv)
    names = hook_profiles() if a.all else a.names
    if not names:
        ap.error('name a profile or use --all (profiles with hooks: %s)' % ', '.join(hook_profiles()))
    try:
        exe = sjasm.find()
    except sjasm.Missing as e:
        print(e)
        return 3
    ok = all([run(n, exe, a.check, a.add_sym) for n in names])
    return 0 if ok else 1


if __name__ == '__main__':
    import stoplog
    own = [x for x in sys.argv[1:] if not x.startswith('-')]
    sys.exit(stoplog.logged('asm2profile', own[0] if own and not {'--check', '--all'} & set(sys.argv) else '', main))
