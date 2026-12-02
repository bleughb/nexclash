"""Setup check: what NexClash needs, what is installed, and where each tool comes from.

    python tools/setup_check.py            one line per tool; exit 1 when a required one is missing or wrong
    python tools/setup_check.py --json     the same as JSON (for any AI agent or script)

It only looks. It never downloads, builds or installs anything: every tool comes from its own project (the URL
on its line), installed by the user or their agent. Versions wanted are read from requirements.txt,
tools/sjasmplus/pin.json and tools/zx0/pin.json - never written here a second time.
"""
import importlib.metadata as md
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYTHON_MIN = (3, 10)                                   # README "Install"


def _requirements():
    """-> [(name, operator, version)] from requirements.txt."""
    out = []
    for line in open(os.path.join(ROOT, 'requirements.txt'), encoding='utf-8'):
        m = re.match(r'\s*([A-Za-z0-9_.-]+)\s*(==|>=)\s*([0-9][0-9A-Za-z.]*)', line)
        if m:
            out.append(m.groups())
    return out


def _num(v):
    return tuple(int(x) for x in re.findall(r'\d+', v)[:3])


def _run(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return (r.stdout + r.stderr).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def _row(tool, need, wanted, found, ok, source, why):
    return {'tool': tool, 'need': need, 'wanted': wanted, 'found': found or 'not found', 'ok': bool(ok),
            'source': source, 'for': why}


PIP_WHY = {'skoolkit': ('https://github.com/skoolkid/skoolkit', 'snapshots, ROM, emulation (every command)'),
           'pillow': ('https://github.com/python-pillow/Pillow', 'colour sheets, recolour, previews'),
           'numpy': ('https://github.com/numpy/numpy', 'a few engines\' builds and checks')}


def rows():
    out = [_row('Python', 'required', '>=%d.%d' % PYTHON_MIN, '%d.%d.%d' % sys.version_info[:3],
                sys.version_info[:2] >= PYTHON_MIN, 'https://www.python.org/downloads/', 'everything')]
    for name, op, want in _requirements():
        try:
            got = md.version(name)
        except md.PackageNotFoundError:
            got = None
        ok = got is not None and (got == want if op == '==' else _num(got) >= _num(want))
        src, why = PIP_WHY.get(name.lower(), ('https://pypi.org/project/%s/' % name, ''))
        out.append(_row(name, 'required', op + want, got, ok, src + ' (pip install -r requirements.txt)', why))

    pin = json.load(open(os.path.join(ROOT, 'tools', 'sjasmplus', 'pin.json'), encoding='utf-8'))
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'sjasmplus'))
    import sjasm
    exe = sjasm.bundled()
    for cand in (os.path.join(sjasm.CACHE, 'sjasmplus'), os.path.join(sjasm.CACHE, 'sjasmplus.exe'),
                 shutil.which('sjasmplus')):
        exe = exe or (cand if sjasm._ok(cand) else None)
    other = shutil.which('sjasmplus')
    found = pin['version'] if exe else ('%s (not the pinned one)' % sjasm._version(other) if other else None)
    out.append(_row('sjasmplus', 'only to edit hook sources (asm/)', '==' + pin['version'], found, exe,
                    '%s tag %s: build it (%s) or take that release; tools/sjasmplus/README.md' %
                    (pin['repo'], pin['tag'], pin['make']), 'assembling hooks; builds read stored hex'))

    zpin = json.load(open(os.path.join(ROOT, 'tools', 'zx0', 'pin.json'), encoding='utf-8'))
    cc = next((c for c in ('cc', 'gcc', 'clang') if shutil.which(c)), None)
    zdirs = (os.path.join(ROOT, 'tools', 'zx0'),
             os.path.join(os.path.dirname(sjasm.CACHE), 'zx0-' + zpin['commit'][:7]))
    zexe = next((p for d in zdirs for p in (os.path.join(d, 'zx0.exe'), os.path.join(d, 'zx0')) if os.path.isfile(p)),
                None)
    out.append(_row('ZX0 compressor', 'only for .nxc output', 'commit ' + zpin['commit'][:7],
                    zexe or (cc and 'C compiler %s (builds it on first use)' % cc),
                    zexe or cc, zpin['repo'] + ' at that commit; tools/zx0/README.md',
                    '.nxc packages; without it a build keeps its .nex files'))

    git = _run(['git', '--version'])
    out.append(_row('git', 'to contribute or work from a checkout', 'any', git and git.split()[-1], git,
                    'https://git-scm.com/downloads', 'checkout, contribution'))
    for tool, exes, src, why in (
            ('Fuse', ('fuse', 'fuse.exe'), 'https://fuse-emulator.sourceforge.net/', 'making .rzx recordings'),
            ('CSpect', ('CSpect', 'CSpect.exe'), 'https://mdf200.itch.io/cspect', 'trying a .nex before hardware'),
            ('MAME', ('mame', 'mame.exe'), 'https://www.mamedev.org/release.html', 'trying a .nex (tbblue)')):
        exe = next((shutil.which(e) for e in exes if shutil.which(e)), None)
        out.append(_row(tool, 'optional', 'any', exe and 'on PATH', True, src,
                        why + ('' if exe else '; not on PATH (fine if you run it by its full path)')))
    return out


def main(argv):
    rs = rows()
    bad = [r['tool'] for r in rs if not r['ok'] and r['need'] == 'required']
    if '--json' in argv:
        print(json.dumps(rs, indent=1))
        return 1 if bad else 0
    else:
        for r in rs:
            print('%-4s %-15s %-12s found: %s' % ('OK' if r['ok'] and r['found'] != 'not found' else 'MISS' if r['need'] == 'required' else 'none', r['tool'], r['wanted'], r['found']))
            if not r['ok'] or r['found'] == 'not found':
                print('       need: %s. From: %s' % (r['need'], r['source']))
    print('setup check: %s' % ('PASS' if not bad else 'FAIL (%s)' % ', '.join(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
