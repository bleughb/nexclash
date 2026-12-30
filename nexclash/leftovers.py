"""The toolkit's temporary folders: a program removes its own at its end; what stopped runs left is listed, and removed only by a person's command.

folder(prefix)                              a temporary folder that goes with the program
python -m nexclash.leftovers [--days N]     list what lies in the temporary folder under this toolkit's names (nexclash_<what>_...), untouched for
                                            N days (default 7): count and size by kind. Removes nothing
python -m nexclash.leftovers --delete       the same list, then remove exactly what it lists
No other program calls the second: the temporary folder is shared, another run may still need its files, and some are kept on purpose.
"""
import argparse
import atexit
import os
import re
import shutil
import tempfile
import time

DAYS = 7
NAME = re.compile(r'(nexclash_[a-z0-9]+(?:_[a-z0-9]+)*)_[A-Za-z0-9_]{8}(\.\w+)?$')      # tempfile adds eight characters


def folder(prefix):
    path = tempfile.mkdtemp(prefix=prefix)
    atexit.register(shutil.rmtree, path, True)
    return path


def _measure(path):
    """-> (the latest change in it, its bytes); a link is not followed"""
    st = os.lstat(path)
    last, size = st.st_mtime, 0 if os.path.isdir(path) else st.st_size
    for d, dirs, files in os.walk(path):
        for n in dirs + files:
            st = os.lstat(os.path.join(d, n))
            last, size = max(last, st.st_mtime), size + (st.st_size if n in files else 0)
    return last, size


def old(where=None, days=DAYS):
    """-> [(path, kind, bytes)]: the toolkit's names in the temporary folder with nothing in them changed for `days` days"""
    where, limit, out = where or tempfile.gettempdir(), time.time() - days * 86400, []
    for n in sorted(os.listdir(where)):
        p, m = os.path.join(where, n), NAME.match(n)
        if not m or os.path.islink(p):
            continue
        try:
            last, size = _measure(p)
        except OSError:                             # in use, or going away just now
            continue
        if last < limit:
            out.append((p, m.group(1), size))
    return out


def lines(found, days):
    kinds = {}
    for _, kind, size in found:
        n, b = kinds.get(kind, (0, 0))
        kinds[kind] = n + 1, b + size
    return ['%6d  %9.1f MB  %s_*' % (n, b / 1e6, k) for k, (n, b) in sorted(kinds.items())] + [
        '%d entries, %.1f MB, untouched for %g days or more' % (len(found), sum(x[2] for x in found) / 1e6, days)]


def main(argv=None, where=None, say=print):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--days', type=float, default=DAYS)
    ap.add_argument('--delete', action='store_true', help='remove what is listed')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        bad = selfcheck()
        say('\n'.join(bad) or 'leftovers selfcheck: OK')
        return 1 if bad else 0
    found = old(where, a.days)
    say('\n'.join(lines(found, a.days)))
    if not a.delete:
        say('Nothing removed: --delete removes these. First ask whoever else works on this computer.')
        return 0
    for p, _, _ in found:
        if os.path.isdir(p):
            shutil.rmtree(p, True)
        else:
            try:
                os.remove(p)
            except OSError:
                pass
    left = [p for p, _, _ in found if os.path.lexists(p)]
    say('%d removed, %d could not be' % (len(found) - len(left), len(left)))
    return 1 if left else 0


def selfcheck():
    """-> failures. In a folder of its own: listing removes nothing, --delete what was listed and nothing else."""
    bad = []
    with tempfile.TemporaryDirectory() as d:
        then = time.time() - (DAYS + 1) * 86400
        for n, is_old in (('nexclash_survey_hw_ab12cd34', True), ('nexclash_selftest_x_y1z2_3', True), ('nexclash_new_ab12cd34', False),
                          ('nexclash_busy_ab12cd34', True), ('nexclash_games', True), ('my_nexclash_run_ab12cd34', True), ('other', True)):
            sub = os.path.join(d, n, 'sub')
            os.makedirs(sub)
            f = os.path.join(sub, 'f')
            with open(f, 'w') as h:
                h.write('x' * 1000)
            for q in (f, sub, os.path.dirname(sub)) if is_old else ():
                if not ('busy' in n and q == f):        # busy: an old folder with a file of today, two levels down
                    os.utime(q, (then, then))
        log = os.path.join(d, 'nexclash_command_ab12cd34.log')
        with open(log, 'w') as h:
            h.write('x')
        os.utime(log, (then, then))
        was, said = sorted(os.listdir(d)), []
        code = main([], d, said.append)
        if (code or sorted(os.listdir(d)) != was or '3 entries, 0.0 MB' not in said[0] or 'nexclash_survey_hw_*' not in said[0]
                or '--delete' not in said[-1]):
            bad.append('leftovers: the list: %s %s' % (code, said))
        code = main(['--delete'], d, said.append)
        gone = sorted(set(was) - set(os.listdir(d)))
        want = ['nexclash_command_ab12cd34.log', 'nexclash_selftest_x_y1z2_3', 'nexclash_survey_hw_ab12cd34']
        if code or gone != want or '3 removed' not in said[-1]:
            bad.append('leftovers: --delete took %s: %s' % (gone, said[-1]))
    return bad


if __name__ == '__main__':
    raise SystemExit(main())
