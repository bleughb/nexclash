"""The second zip of a contribution (GPL-3.0-or-later): the game files the maintainer verifies against.

`contribute NAME --reference` writes `<first zip>_reference.zip` beside the toolkit zip: the files the game's record names as
inputs (snapshot, recordings, tapes, assets; with a finish proof its state pack instead of the recordings) found in the
contributor's reference folder, plus REFERENCE.json (game, each file's role, size and MD5, and the MD5 of the toolkit zip it
belongs to). It holds game files: it goes to the maintainer privately and is never attached to a public pull request or
issue. tools/import_reference.py is the maintainer's side.

Also here: the run journal member of the first zip (scrubbed again with the runner's own function)."""
import hashlib
import json
import os
import re
import sys
import zipfile

MANIFEST = 'REFERENCE.json'
MAX_FILE = 256 * 1024 * 1024          # one game file
MAX_TOTAL = 1024 * 1024 * 1024        # the whole pack
MAX_JOURNAL = 512 * 1024
SLUG = re.compile(r'^[a-z0-9][a-z0-9_]*$')
HEX32 = re.compile(r'^[0-9a-f]{32}$')


def md5_bytes(data):
    return hashlib.md5(data).hexdigest()


def stem(name):
    return re.sub(r'[^a-z0-9]+', '_', name.lower()).strip('_')


def record_path(root, name):
    return os.path.join(root, 'docs', 'records', stem(name) + '.json')


def record_inputs(rec):
    """Every game file a record names as an input -> [{role, name, path, md5}] (an entry marked missing has no file)."""
    ref = rec.get('reference') or rec.get('name')
    out, seen = [], set()

    def add(role, e):
        if not isinstance(e, dict) or e.get('missing') or not e.get('md5'):
            return
        path = e.get('path') or '%s/%s' % (ref, e.get('name'))
        if path not in seen:
            seen.add(path)
            out.append({'role': e.get('role') or e.get('note') or role, 'name': e.get('name') or path.rsplit('/', 1)[-1],
                        'path': path, 'md5': e['md5']})
    inp = rec.get('inputs') or {}
    add('snapshot', inp.get('snapshot'))
    proof = ((rec.get('finish_proof') or {}).get('pack') or {}).get('md5')
    for e in inp.get('recordings') or []:
        rzx = str(e.get('name', '')).lower().endswith('.rzx')
        if not (rzx and proof):             # a finished game hands in its finish proof's state pack, not the recordings
            add('recording' if rzx else 'input file', e)
    if proof:
        add('finish-proof state pack (nexclash/finproof.py)', rec['finish_proof']['pack'])
    for s in inp.get('tapes') or []:
        for e in s.get('files') or []:
            add('tape (set %s)' % s.get('set', '?'), e)
    for e in inp.get('assets') or []:
        add('asset', e)
    for x in rec.get('rework') or []:
        for e in x.get('inputs') or []:
            add('rework input', e)
    return out


def safe_relative(rel):
    """The path check for a member name: no empty, '.' or '..' part, no backslash, no drive or absolute path."""
    parts = rel.split('/')
    if not rel or any(p in ('', '.', '..') for p in parts) or '\\' in rel or ':' in rel:
        raise ValueError('refused path: ' + rel)
    return rel


def find_file(entry, dirs):
    """The first file under a reference folder whose bytes match the record's MD5 -> (path, None) or (None, why)."""
    why = 'not found in the reference folder'
    for d in dirs:
        p = os.path.join(d, *entry['path'].split('/'))
        if os.path.isfile(p):
            if hashlib.md5(open(p, 'rb').read()).hexdigest() == entry['md5']:
                return p, None
            why = 'found but its MD5 is not the one the record names'
    return None, why


def pack_name(zname):
    return (zname[:-4] if zname.lower().endswith('.zip') else zname) + '_reference.zip'


def write_pack(name, zname, root, dirs=None):
    """Write the reference pack beside toolkit zip `zname`. -> exit code (0 written, 1 nothing written)."""
    rp = record_path(root, name)
    if not os.path.isfile(rp):
        print('No reference pack: this checkout has no record docs/records/%s.json, so there is no list of game files to send.' % stem(name))
        return 1
    rec = json.load(open(rp, encoding='utf-8'))
    if dirs is None:
        from nexclash import common
        dirs = common.reference_dirs()
    found, left = [], []
    for e in record_inputs(rec):
        p, why = find_file(e, dirs)
        if p:
            found.append((e, p))
        else:
            left.append((e, why))
    for e, why in left:
        print('  left out: %s (%s)' % (e['path'], why))
    if not found:
        print('No reference pack written: none of the record\'s input files was found in the reference folder.')
        return 1
    out = pack_name(zname)
    from nexclash import handback
    if handback.inside(out, root):
        print('No reference pack written: %s is inside the checkout, where `git add` can reach game files. Put the first zip '
              'outside it (-o).' % out)
        return 1
    total, files = 0, []
    for e, p in found:
        size = os.path.getsize(p)
        total += size
        if size > MAX_FILE or total > MAX_TOTAL:
            print('No reference pack written: %s makes it larger than the pack limit (%d MB a file, %d MB in all).'
                  % (e['path'], MAX_FILE >> 20, MAX_TOTAL >> 20))
            return 1
        files.append({'role': e['role'], 'name': e['name'], 'path': e['path'], 'size': size, 'md5': e['md5']})
    manifest = {'schema': 1, 'game': rec['name'], 'reference': rec.get('reference') or rec['name'], 'files': files,
                'toolkit_zip': os.path.basename(zname),
                'toolkit_zip_md5': hashlib.md5(open(zname, 'rb').read()).hexdigest()}
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(MANIFEST, json.dumps(manifest, indent=1))
        for e, p in found:
            z.write(p, 'files/' + e['path'])
    print('Reference pack: %s (%d game file(s), %d MB)' % (out, len(found), (total + (1 << 20) - 1) >> 20))
    print('  THIS ZIP CONTAINS GAME FILES. Do NOT attach it to a public pull request or issue.')
    print('  Send it to the maintainer privately (the upload link in CONTRIBUTING.md; never a public pull request or issue), together with the first zip it belongs to (%s). You send it yourself.' % os.path.basename(zname))
    return 0


# ---------------------------------------------------------------------------------------------- the run journal

def _scrub():
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
    try:
        import runner
    except ImportError:
        raise ValueError('tools/runner.py is not in this checkout, so the journal cannot be scrubbed; leave it out')
    finally:
        sys.path.pop(0)
    return runner.scrub


def journal_file(explicit, name, folder=None):
    """--journal FILE, else journal.jsonl beside a RUN.json of this game in the folder the runner was told to use
    (the current folder) -> path or None."""
    if explicit:
        if not os.path.isfile(explicit):
            raise ValueError('--journal file not found: ' + explicit)
        return explicit
    folder = folder or os.getcwd()
    try:
        run = json.load(open(os.path.join(folder, 'RUN.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return None
    j = os.path.join(folder, 'journal.jsonl')
    return j if isinstance(run, dict) and run.get('game') == stem(name) and os.path.isfile(j) else None


def scrubbed_journal(path):
    """The journal's lines passed through the runner's scrub again -> bytes (bad lines dropped). The scrub of
    handback.scrub_value runs first: the runner's stops at the first space of a path."""
    from nexclash import handback
    scrub = _scrub()
    out = []
    for line in open(path, encoding='utf-8', errors='replace'):
        try:
            v = json.loads(line)
        except ValueError:
            continue
        if isinstance(v, dict):
            v, _ = handback.scrub_value(v, handback.private_roots())    # known folders, home folders with spaces, e-mail, tokens
            out.append(json.dumps(scrub(v)))
    data = ('\n'.join(out) + '\n').encode('utf-8') if out else b''
    if len(data) > MAX_JOURNAL:
        raise ValueError('the journal is larger than %d KB' % (MAX_JOURNAL // 1024))
    return data


def journal_stats(data):
    """Counts the knowledge page shows -> dict, or None for an empty journal."""
    rows = []
    for line in data.decode('utf-8', 'replace').splitlines():
        try:
            v = json.loads(line)
        except ValueError:
            continue
        if isinstance(v, dict):
            rows.append(v)
    if not rows:
        return None
    checks = [r for r in rows if r.get('command') == 'check']
    return {'stages': len({r.get('stage') for r in checks if r.get('result') == 'PASS'}),
            'attempts': sum(r.get('result') in ('PASS', 'FAIL') for r in checks),
            'fails': sum(r.get('result') == 'FAIL' for r in checks),
            'parks': sum(r.get('result') == 'FAIL' and r.get('exit') == 3 for r in checks),
            'wall_s': round(sum(r.get('wall_s') or 0 for r in rows), 1)}


def journal_member(explicit, name):
    """-> (bytes, stats) to put in the bundle as journal.jsonl, or (None, None) when there is no journal."""
    path = journal_file(explicit, name)
    if not path:
        return None, None
    data = scrubbed_journal(path)
    stats = journal_stats(data)
    if stats is None:
        return None, None
    print('Run journal: %s (%d stage(s) passed, %d attempt(s), %d fail(s), %d park(s))' % (
        os.path.basename(path), stats['stages'], stats['attempts'], stats['fails'], stats['parks']))
    return data, stats
