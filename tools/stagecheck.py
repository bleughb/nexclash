#!/usr/bin/env python3
"""Check the stage briefs in docs/stages/ (no game data): `python tools/stagecheck.py [--selfcheck]`.

Each docs/stages/*.md must: be within its doccheck BUDGET entry (and have one), contain no local path (drive letter or
user-profile path), name an EXIT line (README, MAINTAINER, RULES, LESSONS excepted), and every `python FILE ...` it shows must name
a file that exists in the repo. --selfcheck plants one failing sample per rule and requires each to be caught.
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
LOCAL_PATH = re.compile(r'\b[A-Za-z]:[\\/]|\\Users\\|/Users/|/home/\w|~[\\/]|%USERPROFILE%|ws' + '-learn', re.I)
PY_CMD = re.compile(r'\bpython3?\s+(?!-)([\w./\\<>-]+\.py)\b')
NO_EXIT = ('README.md', 'MAINTAINER.md', 'RULES.md', 'LESSONS.md')     # LESSONS: the stage pages' shared lesson page


def problems(name, text, budget, size, exists):
    """-> list of problems of one stage page. budget: its cap or None; size: its LF size; exists: path -> bool."""
    out = []
    if budget is None:
        out.append('%s: no doccheck BUDGET entry' % name)
    elif size > budget:
        out.append('%s: %d bytes over its budget %d' % (name, size, budget))
    for i, line in enumerate(text.splitlines(), 1):
        if LOCAL_PATH.search(line):
            out.append('%s:%d: local path pattern' % (name, i))
        for m in PY_CMD.finditer(line):
            p = m.group(1)
            if '<' not in p and not exists(p):
                out.append('%s:%d: command names a missing file %s' % (name, i, p))
    if os.path.basename(name) not in NO_EXIT and not re.search(r'^## EXIT line$', text, re.M):
        out.append('%s: no EXIT line section' % name)
    return out


def check():
    import doccheck
    out = []
    files = sorted(glob.glob(os.path.join(ROOT, 'docs', 'stages', '*.md')))
    if not files:
        out.append('docs/stages: no pages')
    for f in files:
        rel = 'docs/stages/' + os.path.basename(f)
        text = open(f, encoding='utf-8').read()
        out += problems(rel, text, doccheck.BUDGET.get(rel), doccheck.lf_size(f), lambda p: os.path.exists(os.path.join(ROOT, p)))
    return out


def selfcheck():
    ok = '# Page\n\nRun `python tools/doccheck.py`.\n\n## EXIT line\nPasses.\n'
    always = lambda p: True
    never = lambda p: False
    bad = []
    if problems('B9.md', ok, 100, 50, always):
        bad.append('good sample flagged')
    for what, args in (('over budget', (ok, 100, 500, always)), ('no budget entry', (ok, None, 50, always)),
                       ('drive path', (ok + 'see ' + chr(67) + ':' + chr(92) + 'work\n', 100, 50, always)),
                       ('user profile path', (ok + 'in /' + 'Users/me/x\n', 100, 50, always)),
                       ('no EXIT', ('# Page\n', 100, 50, always)),
                       ('missing file', (ok, 100, 50, never))):
        if not problems('B9.md', *args):
            bad.append('planted failure not caught: ' + what)
    return bad


if __name__ == '__main__':
    r = selfcheck() if '--selfcheck' in sys.argv else check()
    for x in r:
        print('FAIL ' + x)
    print('stagecheck %s: %s' % ('selfcheck' if '--selfcheck' in sys.argv else 'pages', 'FAIL' if r else 'PASS'))
    sys.exit(1 if r else 0)
