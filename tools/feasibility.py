"""Prospective feasibility evidence check, called by learncheck (no game dependencies).

New records using a new engine or new own_modules need a feasibility object; existing
records stay exempt unless they opt in. Once present, the object is always checked.
See tools/templates/feasibility.json. Links establish provenance, not technical truth.
"""
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def text(value):
    return isinstance(value, str) and bool(value.strip())


def validate(value, root):
    """-> problems; local evidence is repo-relative, remote evidence is an HTTP(S) URL.
    Remote availability and whether the measurements justify the decision need review.
    """
    if not isinstance(value, dict):
        return ['feasibility must be an object (tools/templates/feasibility.json)']
    bad = []
    for key in ('decision', 'next_experiment'):
        if not text(value.get(key)):
            bad.append('feasibility.%s needs a non-empty answer' % key)
    for key in ('pacing', 'dependencies'):
        entry = value.get(key)
        if not isinstance(entry, dict):
            bad.append('feasibility.%s needs evidence, coverage and result (or not_applicable with a reason)' % key)
            continue
        if 'not_applicable' in entry:
            if not text(entry['not_applicable']) or len(entry) != 1:
                bad.append('feasibility.%s: not_applicable needs a reason and no measurement fields' % key)
            continue
        for field in ('coverage', 'result'):
            if not text(entry.get(field)):
                bad.append('feasibility.%s.%s is missing' % (key, field))
        refs = entry.get('evidence')
        if not isinstance(refs, list) or not refs:
            bad.append('feasibility.%s.evidence needs at least one link' % key)
            continue
        for ref in refs:
            if not text(ref):
                bad.append('feasibility.%s: empty or invalid evidence link' % key)
                continue
            try:
                url = urlsplit(ref)
                remote = url.scheme in ('http', 'https') and bool(url.hostname)
            except ValueError:
                bad.append('feasibility.%s: invalid evidence URL %r' % (key, ref))
                continue
            if remote:
                continue
            local = Path(root) / url.path
            if url.scheme or url.netloc or not url.path or Path(url.path).is_absolute() or \
                    not local.resolve().is_relative_to(Path(root).resolve()) or not local.is_file():
                bad.append('feasibility.%s: evidence file missing or outside repo: %s' % (key, ref))
    return bad


def check_records(current, previous, root):
    """Mappings of repo-relative record path -> JSON. previous=None: no Git baseline.
    A new record may reuse an established engine only without adding own_modules.
    Existing records are not retroactively reassessed, even when edited.
    """
    from nexclash import alpha
    engines = {}
    for rec in (previous or {}).values():
        if rec.get('engine') and not alpha.shown(rec):
            engines.setdefault(rec['engine'], set()).update(rec.get('own_modules', []))
    bad = []
    for path, rec in current.items():
        required = previous is not None and (
            'feasibility' in previous.get(path, {}) or
            ((path not in previous or alpha.shown(previous[path])) and (rec.get('engine') not in engines or
             not set(rec.get('own_modules', [])).issubset(engines[rec['engine']]))))
        if 'feasibility' in rec:
            bad += ['%s: %s' % (path, p) for p in validate(rec['feasibility'], root)]
        elif required and 'feasibility' not in alpha.let_off(rec):      # an alpha has it open; its beta is asked as a new game
            bad.append('%s: feasibility evidence required (tools/templates/feasibility.json)' % path)
    return bad


def blobs(root, rev, folder):
    """{path: bytes} of every file under folder at rev, in two git processes whatever the number of files (one `git show` per
    record was half of learncheck's time at 600 records)."""
    git = lambda args, data=None: subprocess.run(['git'] + args, cwd=root, capture_output=True, input=data, check=True).stdout
    rows = [r.split(b'\t', 1) for r in git(['ls-tree', '-r', '-z', rev, folder]).split(b'\0') if r]
    rows = [(meta.split()[2], path.decode('utf-8')) for meta, path in rows if meta.split()[1] == b'blob']
    data, at, out = git(['cat-file', '--batch'], b''.join(sha + b'\n' for sha, _ in rows)), 0, {}
    for sha, path in rows:                      # "SHA blob SIZE", the bytes, a line end; another answer (missing) is an error
        end = data.index(b'\n', at)
        got, kind, size = data[at:end].split()
        if got != sha or kind != b'blob':
            raise ValueError('git cat-file %s: %r' % (path, data[at:end][:80]))
        out[path] = data[end + 1:end + 1 + int(size)]
        at = end + 2 + int(size)
    return out


def check(root, base):
    current = {p.relative_to(root).as_posix(): json.loads(p.read_text())
               for p in Path(root).glob('docs/records/*.json')}
    previous = None
    if base:
        # ls-tree, rather than changed game notes: adding a record must not evade
        # the gate by reusing an old note file or leaving it out of the PR.
        previous = {path: json.loads(raw) for path, raw in blobs(root, base, 'docs/records').items() if path.endswith('.json')}
    return check_records(current, previous, root)
