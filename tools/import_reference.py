#!/usr/bin/env python3
"""Maintainer: put a contributor's reference pack (the second zip of `contribute --reference`) into a reference checkout.

    python tools/import_reference.py PACK.zip --into REFERENCE_DIR [--apply] [--toolkit-zip FIRST.zip]

The pack is untrusted input: member names are path-checked, sizes capped, duplicates refused, every MD5 must match both the
pack's manifest and the game's record in THIS toolkit checkout (merge the toolkit zip first: a pack for a record that is not
here is refused). Without --apply it prints what it would write. With --apply it writes only under REFERENCE_DIR/<game>/,
never overwrites a file that differs, never commits and never runs git. REFERENCE_DIR is any folder (your reference checkout).
"""
import argparse
import hashlib
import json
import os
import stat
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from nexclash import reference_pack as RP  # noqa: E402

MAX_MANIFEST = 1024 * 1024


def plan(archive, root, into, max_file=RP.MAX_FILE, max_total=RP.MAX_TOTAL):
    """Validate the whole pack before anything is written. -> (manifest, [(target path, bytes, state)]); ValueError if refused.
    state: 'new' | 'same' (already there, identical)."""
    infos = archive.infolist()
    names = [i.filename for i in infos]
    if len(set(names)) != len(names) or len({n.lower() for n in names}) != len(names):
        raise ValueError('duplicate archive members')
    if RP.MANIFEST not in names:
        raise ValueError('not a reference pack (no %s)' % RP.MANIFEST)
    if archive.getinfo(RP.MANIFEST).file_size > MAX_MANIFEST:
        raise ValueError('manifest too large')
    manifest = json.loads(archive.read(RP.MANIFEST))
    game, ref, listed = manifest.get('game'), manifest.get('reference'), manifest.get('files')
    if not isinstance(game, str) or not RP.SLUG.match(game) or not isinstance(ref, str) or not RP.SLUG.match(ref):
        raise ValueError('invalid game name in the manifest')
    if not isinstance(listed, list):
        raise ValueError('invalid file list in the manifest')
    recfile = os.path.join(root, 'docs', 'records', game + '.json')
    if not os.path.isfile(recfile):
        raise ValueError('no record for %s in this checkout: merge the toolkit zip first' % game)
    rec = json.load(open(recfile, encoding='utf-8'))
    if (rec.get('reference') or rec.get('name')) != ref:
        raise ValueError('the pack names reference folder %s, the record names %s' % (ref, rec.get('reference') or rec.get('name')))
    expected = {e['path']: e['md5'] for e in RP.record_inputs(rec)}
    declared, total = {}, 0
    for e in listed:
        path, md5 = (e or {}).get('path'), (e or {}).get('md5')
        if not isinstance(path, str) or not isinstance(md5, str) or not RP.HEX32.match(md5) or path in declared:
            raise ValueError('invalid or repeated manifest entry: %r' % (path,))
        RP.safe_relative(path)
        if path.split('/')[0] != ref:
            raise ValueError('outside the game folder %s/: %s' % (ref, path))
        declared[path] = md5
    out, members = [], set()
    base = os.path.realpath(into)
    for info in infos:
        name = info.filename
        if name == RP.MANIFEST or info.is_dir():
            continue
        if not name.startswith('files/'):
            raise ValueError('unknown pack member: ' + name)
        if stat.S_ISLNK(info.external_attr >> 16):
            raise ValueError('refused archive symlink: ' + name)
        rel = RP.safe_relative(name[len('files/'):])
        members.add(rel)
        if rel not in declared:
            raise ValueError('member not in the manifest: ' + rel)
        total += info.file_size
        if info.file_size > max_file or total > max_total:
            raise ValueError('pack too large (limit %d MB a file, %d MB in all)' % (max_file >> 20, max_total >> 20))
        data = archive.read(info)
        if len(data) != info.file_size or hashlib.md5(data).hexdigest() != declared[rel]:
            raise ValueError('MD5 mismatch against the manifest: ' + rel)
        if expected.get(rel) != declared[rel]:
            raise ValueError('%s is not an input of the %s record, or its MD5 is not the record\'s' % (rel, game))
        target = os.path.join(base, *rel.split('/'))
        for p in [target] + [os.path.join(base, *rel.split('/')[:i]) for i in range(1, len(rel.split('/')))]:
            if os.path.islink(p):
                raise ValueError('refused symlink in the destination: ' + rel)
        if os.path.exists(target):
            if not os.path.isfile(target):
                raise ValueError('destination is not a file: ' + rel)
            if hashlib.md5(open(target, 'rb').read()).hexdigest() != declared[rel]:
                raise ValueError('a different file is already there, not overwritten: ' + rel)
            out.append((target, data, 'same'))
        else:
            out.append((target, data, 'new'))
    if members != set(declared):
        raise ValueError('manifest and archive members differ')
    return manifest, out


def apply(out):
    for target, data, state in out:
        if state != 'new':
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = target + '.part'
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, target)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('pack')
    ap.add_argument('--into', required=True, help='the reference folder (it holds <game>/ folders)')
    ap.add_argument('--apply', action='store_true', help='write the files (default: only print what would be written)')
    ap.add_argument('--toolkit-zip', help='the first zip: its MD5 must be the one the manifest names')
    a = ap.parse_args(argv)
    if not os.path.isdir(a.into):
        sys.exit('--into must be an existing folder')
    try:
        with zipfile.ZipFile(a.pack) as z:
            manifest, out = plan(z, ROOT, a.into)
        if a.toolkit_zip and hashlib.md5(open(a.toolkit_zip, 'rb').read()).hexdigest() != manifest.get('toolkit_zip_md5'):
            raise ValueError('that is not the toolkit zip this pack belongs to')
    except (ValueError, KeyError, OSError, zipfile.BadZipFile) as e:
        print('reference pack refused: %s' % e)
        return 1
    print('game %s, belongs to toolkit zip %s (MD5 %s)' % (manifest['game'], manifest.get('toolkit_zip'), manifest.get('toolkit_zip_md5')))
    for target, data, state in out:
        print('  %-5s %s  (%d bytes)' % ('write' if state == 'new' else 'same', os.path.relpath(target, a.into).replace(os.sep, '/'), len(data)))
    if a.apply:
        apply(out)
        print('written: %d file(s); nothing committed.' % sum(s == 'new' for _, _, s in out))
    else:
        print('dry run: nothing written (add --apply).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
