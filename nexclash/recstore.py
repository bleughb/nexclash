"""Read access to the evidence records (docs/records/<game>.json): load one, load all; and the ROM identity a
verification models (a stamp compares it).

Builds and verifications read the records (a record's pin, the engine an .nxc names, a recording's name); they import
THIS file, not records.py, which also holds the plan, the views and the stamps (maintenance, not part of any build):
records.py is therefore not a dependency of a game's evidence. Keep it to reading."""
import glob
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECORDS = os.path.join(ROOT, 'docs', 'records')


def load(name):
    return json.load(open(os.path.join(RECORDS, name + '.json'), encoding='utf-8'))


def all_records():
    return [json.load(open(p, encoding='utf-8')) for p in sorted(glob.glob(os.path.join(RECORDS, '*.json')))]


def not_supported(path, rows=None):
    """'not supported: ...' when this file is a dump known not to work (docs/unsupported_dumps.json, by its MD5), else None. The builds, the gate and
    the survey ask it before anything is made. A game's .nxc names the same dumps with their `message` (nxc.py reject)."""
    if not os.path.isfile(path):                             # the build says what is wrong with it
        return None
    if rows is None:
        with open(os.path.join(ROOT, 'docs', 'unsupported_dumps.json'), encoding='utf-8') as f:
            rows = json.load(f)
    with open(path, 'rb') as f:
        md5 = hashlib.md5(f.read()).hexdigest()
    row = next((r for r in rows if r['md5'] == md5), None)
    return row and 'not supported: %s (%s). %s %s' % (row['dump'], row['of'], row['message'], row['why'])


def rom_identity():
    """MD5 (16 hex) of the system ROM a verification models now ($NEXCLASH_NEXT_ROM), None without one."""
    p = os.environ.get('NEXCLASH_NEXT_ROM')
    return hashlib.md5(open(p, 'rb').read()).hexdigest()[:16] if p and os.path.isfile(p) else None
