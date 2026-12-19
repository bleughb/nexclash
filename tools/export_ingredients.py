#!/usr/bin/env python3
"""Export a NexClash game's shared ingredients as an INGREDIENTS 0.3 pack folder (the format NXC's machines share in
the private repository jattree/nxc-common; docs/formats/NXC_COMMON.md). Nothing of a game is in this repository: the
pack is made from the player's own game file and the maintainers' reference folder, and written outside it.

    python tools/export_ingredients.py GAME --game FILE --reference DIR --out DIR
        [--recipe PUBLISHED.nxcr] [--game-id ID] [--nxc-common CHECKOUT] [--into EXISTING_PACK_DIR]
    python tools/export_ingredients.py --selfcheck [--nxc-common CHECKOUT]

GAME is the record's name (docs/records/GAME.json). What goes in:
  - game_id: --game-id, else the engine's PACK_GAME_ID, else the catalogue entry whose file MD5 is the game file's
    (with --nxc-common). An ID is never made here: a game with none needs one assigned in the catalogue first.
  - title: the record's.
  - trainers: the published recipe's cheats (--recipe), by name, each with `implemented` naming that recipe. The
    standard IDs where the name is one of them, else game.<name>.
  - credits: Jon's only (the recipe's credits to anyone else are left out, and an adapter crediting anyone else stops
    the export).
  - palettes and art: from the game's adapter, tools/ingredients/GAME.py (`export(ctx)`), if it has one. Each painted
    figure records the original frame's shape hash, read from the player's own file; every colour stays the painter's
    (renamed to the format's levels, never reduced).
The game file must have the record's MD5 (and a SHA-256 the recipe lists, with --recipe); each reference file an
adapter reads must have its record MD5. With --into, the pack is merged into an existing one by addition only: a key
it already has must stay byte for byte, or the export stops. With --nxc-common, the pack is checked by that
checkout's own tools/check_format.py, run on a copy (NexClash never needs the checkout to build or verify a game).
"""
import argparse
import copy
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

FORMAT, VERSION, PLATFORM = 'NXC-INGREDIENTS', '0.3', 'zx-spectrum'
GAME_ID = re.compile(r'^[a-z0-9]+(-[a-z0-9]+)*-[0-9]{4}$')
MACHINE_TOKEN = re.compile(r'(^|-)(48k|128k|plus3|464|6128|cpc-plus|gx4000|next|aurora)-[0-9]{4}$')
ITEM_ID = re.compile(r'^[a-z][a-z0-9._-]*$')
FLOOR = [n * 255 // 7 for n in range(8)]          # the format's 3-bit levels
ROUNDED = [round(n * 255 / 7) for n in range(8)]   # the same levels as painters' PNGs often write them
ZX_TIER = {'pixel_clock_hz': 7000000, 'rows_per_scanline': 1}
CREDIT_WHO = 'Jon Attree'      # a pack exported from here credits Jon only (docs/formats/NXC_COMMON.md)
ROLES = ('patch', 'colours', 'art', 'translation', 'font', 'audio', 'reverse-engineering', 'project-lead')
# A pack carries no CPU address, bank or offset: refused in every label and note this tool writes.
NO_PLACE = [re.compile(p) for p in (
    r'0x[0-9A-Fa-f]+', r'\$[0-9A-Fa-f]{3,}', r'(?<!\w)(?=[0-9A-Fa-f]*[0-9])(?=[0-9A-Fa-f]*[A-Fa-f])[0-9A-Fa-f]{3,6}(?!\w)',
    r'(?i)\b(bank|banks|offset|offsets|address|addresses|addr|page \d+|slot \d+)\b', r'(?<![\w#])[0-9]{5}(?!\w)')]
STANDARD_CHEATS = [
    (re.compile(r'^(infinite|unlimited) lives$', re.I), 'infinite_lives', None),
    (re.compile(r'^(immunity|invulnerability|invincibility)$', re.I), 'immunity', None),
    (re.compile(r'^(no time-?out|infinite time|unlimited time|ignore time limit)$', re.I), 'no_timeout', None),
    (re.compile(r'^start (?:with )?(\d+) lives$', re.I), 'start_lives', 'n'),
    (re.compile(r'^start (?:at|on|from) level (\d+)$', re.I), 'start_level', 'n'),
]


class ExportError(ValueError):
    pass


def placeless(text, where):
    for rx in NO_PLACE:
        m = rx.search(text)
        if m:
            raise ExportError('%s: %r looks like an address, bank or offset (%r): a pack carries none' % (where, text, m.group(0)))
    return text


def on_grid(rgb, where):
    """(r, g, b), each a 3-bit level written floored or rounded -> the format's floored levels. Renames, never reduces:
    any other value is refused (a narrower colour is a painter's job)."""
    out = []
    for c in rgb:
        if c in FLOOR:
            out.append(c)
        elif c in ROUNDED:
            out.append(FLOOR[ROUNDED.index(c)])
        else:
            raise ExportError('%s: colour %r is not a Next 9-bit colour; colours are never reduced here' % (where, tuple(rgb)))
    return tuple(out)


def nine(rgb):
    r, g, b = (FLOOR.index(c) for c in rgb)
    return r << 6 | g << 3 | b


def hexcolour(rgb):
    return '#%02X%02X%02X' % tuple(rgb)


def frame_shape(width, height, ink):
    """nxc.frame-shape@1 of a frame: width and height (u16 little-endian), then each row top first, one bit a pixel,
    the leftmost in the top bit, padded to a byte; a bit is set where the frame draws ink (never its mask)."""
    out = bytearray(struct.pack('<HH', width, height))
    for y in range(height):
        row = bytearray((width + 7) // 8)
        for x in range(width):
            if ink(x, y):
                row[x >> 3] |= 0x80 >> (x & 7)
        out += row
    return hashlib.sha256(bytes(out)).hexdigest()


def cheat_id(name):
    """A cheat's name -> (ID, params): a standard ID where the name is one, else game.<name>."""
    for rx, cid, param in STANDARD_CHEATS:
        m = rx.match(name.strip())
        if m:
            return cid, ({param: int(m.group(1))} if param else None)
    slug = re.sub(r'[^a-z0-9]+', '_', name.lower()).strip('_')
    if not slug or not slug[0].isalpha():
        slug = 'cheat_' + slug
    return 'game.' + slug, None


class Pack:
    """An ingredients pack being made: the JSON and the files beside it."""

    def __init__(self, game_id, title, publisher=None):
        if not GAME_ID.match(game_id) or MACHINE_TOKEN.search(game_id):
            raise ExportError('game_id %r is not a canonical game ID' % game_id)
        self.doc = {'format': FORMAT, 'format_version': VERSION, 'game_id': game_id, 'title': title}
        if publisher:
            self.doc['publisher'] = publisher
        self.files = {}
        self.notes = []          # for the report: what was left out and why

    def _section(self, name):
        return self.doc.setdefault(name, {})

    def _new(self, section, key):
        if not ITEM_ID.match(key) and section != 'trainers':
            raise ExportError('%s ID %r is not a valid ID' % (section, key))
        if key in self.doc.get(section, {}):
            raise ExportError('%s %r is made twice' % (section, key))

    def palette(self, pid, label, colours, source, transparent_index=None, notes=None):
        self._new('palettes', pid)
        cols = [on_grid(c, 'palette %s' % pid) for c in colours]
        entry = {'label': placeless(label, pid), 'origin': 'next-9bit', 'codec': 'nxc.palette-rgb888@1'}
        if transparent_index is not None:
            entry['transparent_index'] = transparent_index
        entry['colors_rgb888'] = [hexcolour(c) for c in cols]
        entry['next_9bit'] = [nine(c) for c in cols]
        if notes:
            entry['notes'] = placeless(notes, pid)
        entry['source'] = dict(source)
        self._section('palettes')[pid] = entry

    def figure(self, aid, label, pixels, frame, source, folder='figures'):
        """pixels: rows of (r, g, b, a), alpha 0 or 255, opaque colours Next 9-bit; frame: (width, height, ink(x, y)), the
        original frame the painting stands for, read from the player's file."""
        self._new('art', aid)
        from PIL import Image
        h, w = len(pixels), len(pixels[0])
        flat = []
        for y, row in enumerate(pixels):
            if len(row) != w:
                raise ExportError('art %s: row %d is %d wide, not %d' % (aid, y, len(row), w))
            for p in row:
                if p[3] not in (0, 255):
                    raise ExportError('art %s: alpha %d: only 0 or 255' % (aid, p[3]))
                flat.append(on_grid(p[:3], 'art %s' % aid) + (255,) if p[3] else (0, 0, 0, 0))
        im = Image.new('RGBA', (w, h))
        im.putdata(flat)
        buf = io.BytesIO()
        im.save(buf, format='PNG', optimize=False)
        data = buf.getvalue()
        path = 'art/%s/%s.png' % (folder, aid)
        self.files[path] = data
        tier = dict(ZX_TIER, codec='nxc.png@1', path=path, sha256=hashlib.sha256(data).hexdigest(),
                    source_graphics={'platform': PLATFORM, 'codec': 'nxc.frame-shape@1',
                                     'frame_sha256': frame_shape(*frame)},
                    source=dict(source))
        self._section('art')[aid] = {'label': placeless(label, aid), 'tiers': {'zx-1x': tier}}

    def trainer(self, name, implemented, notes=None):
        cid, params = cheat_id(name)
        self._new('trainers', cid)
        entry = {'label': placeless(name, cid), 'default': False}
        if params:
            entry['params'] = params
        if notes:
            entry['notes'] = placeless(notes, cid)
        entry['implemented'] = [dict(implemented, asset=name)]
        self._section('trainers')[cid] = entry
        return cid

    def credit(self, who, role, assets=()):
        if role not in ROLES:
            raise ExportError('credit role %r is not one of %s' % (role, ', '.join(ROLES)))
        for c in self.doc.setdefault('credits', []):
            if c['who'] == who and c['role'] == role:
                c['assets'] += [a for a in assets if a not in c['assets']]
                return
        self.doc['credits'].append({'who': who, 'role': role, 'assets': list(assets)})

    def json_bytes(self, doc=None):
        return (json.dumps(doc or self.doc, indent=1, ensure_ascii=False) + '\n').encode('utf-8')


def merge_into(old, new):
    """Addition only: every key `old` has stays as it is; -> (merged doc, conflicts). A cheat both name gains the other's
    `implemented` item for a platform it lacks; a credit (who, role) both have gains the assets it lacks."""
    out, bad = copy.deepcopy(old), []
    for k in ('format', 'format_version', 'game_id'):
        if old.get(k) != new.get(k):
            bad.append('%s: %r in the pack, %r here' % (k, old.get(k), new.get(k)))
    for section in ('palettes', 'art', 'fonts', 'translations', 'audio', 'achievements', 'trainers'):
        for key, val in (new.get(section) or {}).items():
            have = (old.get(section) or {}).get(key)
            if have is None:
                out.setdefault(section, {})[key] = val
            elif section == 'trainers' and {x: have.get(x) for x in have if x != 'implemented'} == \
                    {x: val.get(x) for x in val if x != 'implemented'}:
                plats = {s['platform'] for s in have.get('implemented', [])}
                add = [s for s in val.get('implemented', []) if s['platform'] not in plats]
                same = [s for s in val.get('implemented', []) if s['platform'] in plats and s not in have['implemented']]
                if same:
                    bad.append('trainers %s: the pack names another recipe for %s' % (key, same[0]['platform']))
                out['trainers'][key].setdefault('implemented', []).extend(add)
            elif have != val:
                bad.append('%s %s: the pack has another value' % (section, key))
    for c in new.get('credits') or []:
        for o in out.setdefault('credits', []):
            if o['who'] == c['who'] and o['role'] == c['role']:
                o.setdefault('assets', []).extend(a for a in c.get('assets', []) if a not in o.get('assets', []))
                break
        else:
            out['credits'].append(c)
    return out, bad


def write_pack(pack, out_dir, into=None):
    """-> the pack's folder. into: an existing pack folder to add to (its files are never changed)."""
    doc, files = pack.doc, dict(pack.files)
    if into:
        old = json.load(open(os.path.join(into, 'ingredients.json'), encoding='utf-8'))
        doc, bad = merge_into(old, doc)
        for rel, data in files.items():
            p = os.path.join(into, rel)
            if os.path.exists(p) and open(p, 'rb').read() != data:
                bad.append('file %s: the pack has another' % rel)
        if bad:
            raise ExportError('not an addition: ' + '; '.join(bad))
    dest = os.path.join(out_dir, doc['game_id'])
    if into and os.path.abspath(into) != os.path.abspath(dest):
        if os.path.exists(dest):
            shutil.rmtree(dest)
        shutil.copytree(into, dest)
    os.makedirs(dest, exist_ok=True)
    for rel, data in files.items():
        p = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(data)
    with open(os.path.join(dest, 'ingredients.json'), 'wb') as f:
        f.write(pack.json_bytes(doc))
    return dest


def run_checker(nxc_common, pack_dir):
    """nxc-common's own tools/check_format.py on a copy of its spec, tools and fonts with this pack alone. -> (status, text)"""
    gid = os.path.basename(os.path.normpath(pack_dir))
    with tempfile.TemporaryDirectory() as tmp:
        for d in ('spec', 'tools', 'fonts'):
            src = os.path.join(nxc_common, d)
            if os.path.isdir(src):
                shutil.copytree(src, os.path.join(tmp, d), ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(pack_dir, os.path.join(tmp, 'ingredients', gid))
        safe = ['-P'] if sys.version_info >= (3, 11) else []     # -P (3.11+): no script dir or cwd first; user site kept
        r = subprocess.run([sys.executable] + safe + [os.path.join(tmp, 'tools', 'check_format.py'), gid],
                           capture_output=True, text=True, cwd=tmp)
        return r.returncode, (r.stdout + r.stderr).strip()


def catalogue(nxc_common):
    """{game_id: (file, entry)} over every machine's catalogue file."""
    out = {}
    cdir = os.path.join(nxc_common, 'catalogue')
    for name in sorted(os.listdir(cdir)):
        if name.endswith('.json'):
            for gid, e in json.load(open(os.path.join(cdir, name), encoding='utf-8')).items():
                out.setdefault(gid, (name, e))
    return out


def md5_of(path):
    return hashlib.md5(open(path, 'rb').read()).hexdigest()


class Context:
    """What an adapter gets: the player's file (peek, banks), reference files checked by the record's MD5s, the recipe's
    source object, and the pack."""

    def __init__(self, record, game, reference, recipe, pack):
        self.record, self.game, self.reference, self.recipe, self.pack = record, game, reference, recipe, pack
        from nexclash import nxc
        snap = nxc.snapshot_of(open(game, 'rb').read(), nxc.kind_of_name(game))
        self.banks = {k: bytes(v) for k, v in snap.banks.items()}
        top = snap.port7ffd & 7 if snap.is128 else 0                  # the bank paged in at the top, as saved
        self._map = {1: self.banks[5], 2: self.banks[2], 3: self.banks[top]}

    def peek(self, a):
        return self._map[a >> 14][a & 0x3FFF] if a >= 0x4000 else 0

    def asset(self, name):
        """A reference file the record lists, by name, MD5-checked."""
        for a in self.record.get('inputs', {}).get('assets', []):
            if a['name'] == name:
                p = os.path.join(self.reference, os.path.relpath(a['path'], self.record.get('reference', '')))
                if not os.path.isfile(p):
                    raise ExportError('reference file %s not found at %s' % (name, p))
                if md5_of(p) != a['md5']:
                    raise ExportError('reference file %s: MD5 %s, the record has %s' % (name, md5_of(p), a['md5']))
                return p
        raise ExportError('reference file %s: not in the record' % name)

    def source(self, asset):
        if not self.recipe:
            raise ExportError('art and palettes name their recipe: give --recipe')
        return {'platform': PLATFORM, 'recipe': self.recipe['recipe_id'], 'revision': self.recipe['revision'],
                'asset': asset}


def load_adapter(game):
    p = os.path.join(ROOT, 'tools', 'ingredients', game + '.py')
    if not os.path.isfile(p):
        return None
    spec = importlib.util.spec_from_file_location('ingredients_' + game, p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def export(a):
    rec_path = os.path.join(ROOT, 'docs', 'records', a.game_name + '.json')
    if not os.path.isfile(rec_path):
        raise ExportError('no record docs/records/%s.json' % a.game_name)
    record = json.load(open(rec_path, encoding='utf-8'))
    report = {'game': a.game_name, 'checks': [], 'left_out': []}
    want = record.get('inputs', {}).get('snapshot', {}).get('md5')
    got = md5_of(a.game)
    if want and got != want:
        raise ExportError('the game file has MD5 %s; the record\'s is %s' % (got, want))
    report['checks'].append('game file MD5 %s = the record\'s' % got)
    recipe = None
    if a.recipe:
        r = json.load(open(a.recipe, encoding='utf-8'))
        sha = hashlib.sha256(open(a.game, 'rb').read()).hexdigest()
        shas = {f.get('sha256') for t in r.get('targets', {}).values() for f in t.get('files', [])}
        if sha not in shas:
            raise ExportError('the recipe lists no game file with SHA-256 %s' % sha)
        report['checks'].append('the recipe %s revision %d lists the game file' % (r['recipe_id'], r['revision']))
        recipe = {'recipe_id': r['recipe_id'], 'revision': r['revision'], 'doc': r}
    engine = None
    if record.get('engine'):
        try:
            engine = importlib.import_module('nexclash.' + record['engine'])
        except ImportError:
            engine = None
    cat = catalogue(a.nxc_common) if a.nxc_common else None
    gid = a.game_id or getattr(engine, 'PACK_GAME_ID', None)
    if not gid and cat:
        hits = [g for g, (_, e) in cat.items() for t in e.get('refs', {}).get('tosec', []) if t.get('md5') == got]
        gid = hits[0] if len(hits) == 1 else None
    if not gid:
        raise ExportError('no game_id for %s: one must be assigned in the catalogue first (never made here)' % a.game_name)
    if cat is not None:
        if gid not in cat:
            raise ExportError('game_id %s is not in any catalogue file: it must be assigned there first' % gid)
        report['checks'].append('game_id %s is in catalogue/%s' % (gid, cat[gid][0]))
        if recipe and not any(x.get('recipe_id') == recipe['recipe_id'] for x in cat[gid][1].get('recipes', [])):
            report['checks'].append('NOTE: the catalogue does not list recipe %s for %s' % (recipe['recipe_id'], gid))
    pack = Pack(gid, a.title or record.get('game') or a.game_name, a.publisher)
    if recipe:
        impl = {'platform': PLATFORM, 'recipe': recipe['recipe_id'], 'revision': recipe['revision']}
        for t in recipe['doc'].get('catalogue', {}).get('trainers', []):
            pack.trainer(t['name'], impl)
        for c in recipe['doc'].get('credits', []):
            if c['who'] == CREDIT_WHO:
                pack.credit(c['who'], c['role'].lower())
            else:
                report['left_out'].append('the recipe\'s credit to someone else (%s): a pack credits %s only'
                                          % (c['role'], CREDIT_WHO))
    else:
        report['left_out'].append('trainers and credits: no --recipe')
    adapter = load_adapter(a.game_name)
    if adapter:
        ctx = Context(record, a.game, a.reference, recipe, pack)
        out = adapter.export(ctx) or {}
        report['checks'] += out.get('checks', [])
        report['left_out'] += out.get('left_out', [])
    else:
        report['left_out'].append('palettes and art: no adapter tools/ingredients/%s.py' % a.game_name)
    others = sorted({c['who'] for c in pack.doc.get('credits', []) if c['who'] != CREDIT_WHO})
    if others:
        raise ExportError('a pack credits %s only; the adapter credits %s' % (CREDIT_WHO, ', '.join(others)))
    dest = write_pack(pack, a.out, a.into)
    doc = json.load(open(os.path.join(dest, 'ingredients.json'), encoding='utf-8'))
    report.update(game_id=gid, pack=dest, sections={k: len(v) for k, v in doc.items() if isinstance(v, (dict, list))})
    if a.nxc_common:
        status, text = run_checker(a.nxc_common, dest)
        report['check_format'] = 'PASS' if status == 0 else 'FAIL'
        if status:
            report['check_format_output'] = text[-3000:]
    return report


# ---------------------------------------------------------------------------------------------------- selfcheck

def selfcheck(nxc_common=None):
    """Made-up game, no game data: the frame-shape bytes, colour renaming and refusals, cheat IDs, address refusal, the
    addition-only merge; with --nxc-common, the made-up pack through its checker. -> failures"""
    bad = []

    def expect(what, ok):
        if not ok:
            bad.append(what)

    ink = [[1, 0, 0, 0, 0, 0, 0, 1, 1], [0, 1, 1, 0, 0, 0, 0, 0, 0]]          # 9 x 2: two bytes a row
    want = hashlib.sha256(bytes([9, 0, 2, 0, 0x81, 0x80, 0x60, 0x00])).hexdigest()
    expect('frame shape', frame_shape(9, 2, lambda x, y: ink[y][x]) == want)
    expect('colour rename', on_grid((36, 73, 219), 'c') == (36, 72, 218))
    for colour in ((10, 0, 0), (37, 36, 36)):
        try:
            on_grid(colour, 'c')
            bad.append('off-grid colour %r passed' % (colour,))
        except ExportError:
            pass
    expect('cheat IDs', [cheat_id(n) for n in ('Infinite lives', 'Start with 9 lives', 'Start at level 3', 'Faster cars',
                                                'No time-out')] ==
           [('infinite_lives', None), ('start_lives', {'n': 9}), ('start_level', {'n': 3}),
            ('game.faster_cars', None), ('no_timeout', None)])
    for text in ('Sprite at 0xC000', 'POKE 49152', 'the bank 3 copy', 'table at C3E7'):
        try:
            placeless(text, 't')
            bad.append('address passed: %r' % text)
        except ExportError:
            pass
    src = {'platform': PLATFORM, 'recipe': 'nxc.made-up', 'revision': 1, 'asset': 'cars'}
    pack = Pack('made-up-game-1999', 'Made-up Game')
    red, clear = (255, 36, 0, 255), (0, 0, 0, 0)
    pack.figure('figure.car.01', 'A car, frame 1', [[red, clear] * 4 + [red], [clear, red, red] + [clear] * 6],
                (9, 2, lambda x, y: ink[y][x]), src)
    pack.palette('cars', 'The car', [(0, 0, 0), (255, 36, 0)], src, transparent_index=0)
    impl = {'platform': PLATFORM, 'recipe': 'nxc.made-up', 'revision': 1}
    pack.trainer('Infinite lives', impl)
    pack.trainer('Faster cars', impl, notes='The cars go faster.')
    pack.credit('A Painter', 'art', ['figure.car.01', 'cars'])
    for call in (lambda: pack.figure('figure.car.02', 'x', [[(255, 0, 0, 128)]], (1, 1, lambda x, y: 1), src),
                 lambda: pack.trainer('Infinite lives', impl), lambda: Pack('made-up-next-1999', 't'),
                 lambda: pack.credit('A Painter', 'painter')):
        try:
            call()
            bad.append('a refusal passed')
        except ExportError:
            pass
    with tempfile.TemporaryDirectory() as tmp:
        dest = write_pack(pack, os.path.join(tmp, 'out'))
        doc = json.load(open(os.path.join(dest, 'ingredients.json'), encoding='utf-8'))
        tier = doc['art']['figure.car.01']['tiers']['zx-1x']
        data = open(os.path.join(dest, tier['path']), 'rb').read()
        expect('art sha256', hashlib.sha256(data).hexdigest() == tier['sha256'])
        expect('frame hash in the pack', tier['source_graphics']['frame_sha256'] == want)
        from PIL import Image
        with Image.open(os.path.join(dest, tier['path'])) as im:
            expect('art pixels', im.mode == 'RGBA' and im.getpixel((0, 0)) == (255, 36, 0, 255)
                   and im.getpixel((1, 0))[3] == 0)
        expect('palette', doc['palettes']['cars']['colors_rgb888'] == ['#000000', '#FF2400']
               and doc['palettes']['cars']['next_9bit'] == [0, 7 << 6 | 1 << 3])
        # addition only: a new cheat and another machine's item join; a changed entry stops the export
        more = Pack('made-up-game-1999', 'Made-up Game')
        more.trainer('Infinite lives', {'platform': 'amstrad-cpc', 'recipe': 'made-up', 'revision': 2})
        more.trainer('Start at level 2', impl)
        merged = write_pack(more, os.path.join(tmp, 'merged'), into=dest)
        m = json.load(open(os.path.join(merged, 'ingredients.json'), encoding='utf-8'))
        expect('merge adds', set(m['trainers']) == {'infinite_lives', 'game.faster_cars', 'start_level'}
               and [s['platform'] for s in m['trainers']['infinite_lives']['implemented']] == [PLATFORM, 'amstrad-cpc']
               and m['art'] == doc['art'])
        clash = Pack('made-up-game-1999', 'Made-up Game')
        clash.palette('cars', 'The car', [(0, 0, 0), (255, 255, 0)], src, transparent_index=0)
        try:
            write_pack(clash, os.path.join(tmp, 'clash'), into=dest)
            bad.append('a changed palette merged')
        except ExportError:
            pass
        if nxc_common:
            status, text = run_checker(nxc_common, dest)
            expect('nxc-common check_format on the made-up pack: ' + text[-400:], status == 0)
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('game_name', nargs='?', help='the record\'s name (docs/records/GAME.json)')
    ap.add_argument('--game', help='the player\'s own original game file')
    ap.add_argument('--reference', help='the game\'s reference folder (the one its record names)')
    ap.add_argument('--recipe', help='the published .nxcr of the game\'s patch')
    ap.add_argument('--out', help='folder to write <game_id>/ in')
    ap.add_argument('--into', help='an existing pack folder to add to (addition only)')
    ap.add_argument('--game-id', help='the catalogue\'s game_id, where the engine names none')
    ap.add_argument('--title')
    ap.add_argument('--publisher')
    ap.add_argument('--nxc-common', help='a jattree/nxc-common checkout: catalogue lookup and its check_format.py')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        bad = selfcheck(a.nxc_common)
        print('\n'.join('FAIL %s' % b for b in bad) or 'export_ingredients selfcheck: OK')
        return 1 if bad else 0
    if not (a.game_name and a.game and a.reference and a.out):
        ap.error('GAME, --game, --reference and --out are needed')
    try:
        report = export(a)
    except ExportError as e:
        print('export stopped: %s' % e)
        return 1
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return 0 if report.get('check_format', 'PASS') == 'PASS' else 1


if __name__ == '__main__':
    sys.exit(main())
