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


def rom_identity():
    """MD5 (16 hex) of the system ROM a verification models now ($NEXCLASH_NEXT_ROM), None without one."""
    p = os.environ.get('NEXCLASH_NEXT_ROM')
    return hashlib.md5(open(p, 'rb').read()).hexdigest()[:16] if p and os.path.isfile(p) else None
