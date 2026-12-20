#!/usr/bin/env python3
"""Maintainer: put a contributor's reference pack (the second zip of `contribute --reference`) into a reference checkout.

    python tools/import_reference.py PACK.zip --into REFERENCE_DIR --toolkit-zip FIRST.zip [--recordings DIR] [--apply]
        [--allow-type .EXT]

The pack is untrusted input: member names are path-checked (no Windows device names, trailing dots, case clashes), only data
file types are taken (.z80 .sna .szx .rzx .tap .tzx .pzx .dsk .trd .scl .mgt .csw .pok .png .json .scr .bin .rom .pal .256;
any other type needs --allow-type .EXT after you looked at it; scripts and executables are never taken), sizes are capped per
type and in all (each member is streamed, never held in memory), a snapshot, recording or picture must start with its own
magic bytes, and each file's type is printed. Every MD5 must match both the pack's manifest and the game's record in THIS
toolkit checkout (merge the toolkit zip first: a pack for a record that is not here is refused), and the toolkit zip you name
must be the one the pack belongs to. Without --apply it prints what it would write. With --apply it writes only under
REFERENCE_DIR/<game>/, never overwrites a file that differs, never commits and never runs git. REFERENCE_DIR is any folder
(your reference checkout), and what goes in it may be public: look at the list first. Recordings (.rzx) never go there
(GitHub storage, owner 2026-12-19): they go under --recordings DIR (default $NEXCLASH_RECORDINGS, the folder selftest reads
them from), same <game>/<file> layout; with neither, they are listed as held back and not written.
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
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nexclash import reference_pack as RP  # noqa: E402
import merge_contribution as MC  # noqa: E402

MAX_MANIFEST = 1024 * 1024
MAX_FILE = 64 * 1024 * 1024            # a game file of a pack, whatever its type (RP.MAX_FILE is the contributor's own limit)
MAX_TOTAL = 256 * 1024 * 1024
# type -> (largest file in bytes, the magic bytes it must start with or None)
TYPES = {'.z80': (1 << 20, None), '.sna': (1 << 20, None), '.szx': (2 << 20, b'ZXST'), '.rzx': (MAX_FILE, b'RZX!'),
         '.tap': (16 << 20, None), '.tzx': (16 << 20, b'ZXTape!'), '.pzx': (16 << 20, b'PZXT'), '.dsk': (16 << 20, None),
         '.trd': (16 << 20, None), '.scl': (16 << 20, b'SINCLAIR'), '.mgt': (16 << 20, None), '.csw': (16 << 20, None),
         '.pok': (1 << 20, None), '.png': (16 << 20, b'\x89PNG\r\n\x1a\n'), '.json': (1 << 20, None), '.scr': (1 << 20, None),
         '.bin': (16 << 20, None), '.rom': (16 << 20, None), '.pal': (1 << 20, None), '.256': (1 << 20, None)}
EXECUTABLE = (b'\x7fELF', b'#!/', b'\xca\xfe\xba\xbe', b'\xcf\xfa\xed\xfe')
NEVER = ('.exe', '.dll', '.com', '.bat', '.cmd', '.ps1', '.sh', '.py', '.pyc', '.js', '.vbs', '.msi', '.jar', '.lnk')


def kind(rel, head, allow=()):
    """-> (type name for the printout, None) or (None, why refused). `head`: the first bytes of the file."""
    ext = os.path.splitext(rel)[1].lower()
    if ext in NEVER or head.startswith(EXECUTABLE) or (head.startswith(b'MZ') and b'This program' in head[:1024]):
        return None, 'a script or executable, never imported'
    if ext not in TYPES and ext not in allow:
        return None, 'file type %s is not a game-data type (import it by hand, or name it with --allow-type)' % (ext or 'none')
    limit, magic = TYPES.get(ext, (None, None))
    if magic and not head.startswith(magic):
        return None, 'does not start with the %s magic bytes' % ext
    return (ext.lstrip('.') + (' (magic ok)' if magic else '')) if ext in TYPES else 'type allowed by flag ' + ext, None


def stream(archive, info, limit):
    """Hash a member without keeping it: -> (md5, first 1 KB). ValueError when it is larger than `limit` or than its header says."""
    if info.file_size > limit:
        raise ValueError('pack member too large: ' + info.filename)
    md5, count, head = hashlib.md5(), 0, b''
    with archive.open(info) as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            count += len(chunk)
            if count > limit:
                raise ValueError('pack member too large: ' + info.filename)
            head = head or chunk[:1024]
            md5.update(chunk)
    if count != info.file_size:
        raise ValueError('pack member differs from its header: ' + info.filename)
    return md5.hexdigest(), head


def plan(archive, root, into, max_file=MAX_FILE, max_total=MAX_TOTAL, allow=(), recordings=None):
    """Validate the whole pack before anything is written. -> (manifest, [(target path, member name, state, size, kind, md5)]);
    ValueError if refused. state: 'new' | 'same' (already there, identical) | 'held' (a recording and no recordings folder:
    not written); the last item is the MD5. A recording's target is under `recordings`, never under `into`."""
    infos = archive.infolist()
    names = [i.filename for i in infos]
    if len(set(names)) != len(names) or len({n.lower() for n in names}) != len(names):
        raise ValueError('duplicate archive members')
    if len(infos) > 500:
        raise ValueError('too many archive members')
    if RP.MANIFEST not in names:
        raise ValueError('not a reference pack (no %s)' % RP.MANIFEST)
    manifest = json.loads(MC.read_member(archive, archive.getinfo(RP.MANIFEST), MAX_MANIFEST))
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
    rbase = os.path.realpath(recordings) if recordings else None
    for info in infos:
        name = info.filename
        if name == RP.MANIFEST or info.is_dir():
            continue
        if not name.startswith('files/'):
            raise ValueError('unknown pack member: ' + name)
        if stat.S_ISLNK(info.external_attr >> 16):
            raise ValueError('refused archive symlink: ' + name)
        rel = RP.safe_relative(name[len('files/'):])
        bad = MC.name_problem(rel)
        if bad:
            raise ValueError('refused name (%s): %s' % (bad, rel))
        members.add(rel)
        if rel not in declared:
            raise ValueError('member not in the manifest: ' + rel)
        ext = os.path.splitext(rel)[1].lower()
        total += info.file_size
        if total > max_total or info.file_size > min(max_file, TYPES.get(ext, (max_file, None))[0]):
            raise ValueError('pack too large (limit %d MB a file for this type, %d MB in all): %s'
                             % (min(max_file, TYPES.get(ext, (max_file, None))[0]) >> 20, max_total >> 20, rel))
        digest, head = stream(archive, info, min(max_file, TYPES.get(ext, (max_file, None))[0]))
        if digest != declared[rel]:
            raise ValueError('MD5 mismatch against the manifest: ' + rel)
        if expected.get(rel) != declared[rel]:
            raise ValueError('%s is not an input of the %s record, or its MD5 is not the record\'s' % (rel, game))
        what, why = kind(rel, head, allow)
        if why:
            raise ValueError('%s: %s' % (rel, why))
        if ext == '.json':
            try:
                json.loads(archive.read(info))
            except ValueError:
                raise ValueError('%s: not valid JSON' % rel)
        root_ = base
        if ext == '.rzx':                       # recordings stay off the reference folder (it may be public)
            if not rbase:
                out.append((None, name, 'held', info.file_size, what, digest))
                continue
            root_ = rbase
        target = os.path.join(root_, *rel.split('/'))
        for p in [target] + [os.path.join(root_, *rel.split('/')[:i]) for i in range(1, len(rel.split('/')))]:
            if os.path.islink(p):
                raise ValueError('refused symlink in the destination: ' + rel)
        if os.path.exists(target):
            if not os.path.isfile(target):
                raise ValueError('destination is not a file: ' + rel)
            if hashlib.md5(open(target, 'rb').read()).hexdigest() != declared[rel]:
                raise ValueError('a different file is already there, not overwritten: ' + rel)
            out.append((target, name, 'same', info.file_size, what, digest))
        else:
            out.append((target, name, 'new', info.file_size, what, digest))
    if members != set(declared):
        raise ValueError('manifest and archive members differ')
    return manifest, out


def apply(archive, out):
    """Write the new files, streaming each member; its MD5 is checked again on the way (a file that fails is not left)."""
    for target, name, state, size, what, md5 in out:
        if state != 'new':
            continue
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = target + '.part'
        digest = hashlib.md5()
        try:
            with archive.open(name) as src, open(tmp, 'wb') as f:
                for chunk in iter(lambda: src.read(1 << 20), b''):
                    digest.update(chunk)
                    f.write(chunk)
            if digest.hexdigest() != md5:
                raise ValueError('MD5 changed while writing: ' + name)
            os.replace(tmp, target)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)


def has_recording(pack):
    """True when the pack holds an .rzx (or cannot be read: the import refuses it later with the reason)."""
    try:
        with zipfile.ZipFile(pack) as z:
            return any(n.lower().endswith('.rzx') for n in z.namelist())
    except (OSError, zipfile.BadZipFile):
        return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('pack')
    ap.add_argument('--into', required=True, help='the reference folder (it holds <game>/ folders)')
    ap.add_argument('--recordings', default=os.environ.get('NEXCLASH_RECORDINGS'),
                    help='the local recordings folder the .rzx files go to (default $NEXCLASH_RECORDINGS); never the reference folder')
    ap.add_argument('--apply', action='store_true', help='write the files (default: only print what would be written)')
    ap.add_argument('--toolkit-zip', required=True, help='the first zip: its MD5 must be the one the manifest names')
    ap.add_argument('--allow-type', action='append', default=[], metavar='.EXT',
                    help='take this one other (non-executable) file type of the pack after you looked at it')
    a = ap.parse_args(argv)
    if not os.path.isdir(a.into):
        sys.exit('--into must be an existing folder')
    if a.recordings and not os.path.isdir(a.recordings):
        if has_recording(a.pack):
            sys.exit('--recordings must be an existing folder')
        a.recordings = None                     # the pack holds no recording: nothing goes there, so no folder is needed
    if a.recordings and os.path.realpath(a.recordings).startswith(os.path.realpath(a.into) + os.sep):
        sys.exit('--recordings must not be inside the reference folder (it may be public)')
    allow = tuple(x.lower() if x.startswith('.') else '.' + x.lower() for x in a.allow_type)
    try:
        with zipfile.ZipFile(a.pack) as z:
            manifest, out = plan(z, ROOT, a.into, allow=allow, recordings=a.recordings)
        with open(a.toolkit_zip, 'rb') as f:
            first = f.read()
        if hashlib.md5(first).hexdigest() != manifest.get('toolkit_zip_md5'):
            raise ValueError('that is not the toolkit zip this pack belongs to')
        with zipfile.ZipFile(a.toolkit_zip) as t:
            if RP.stem(json.loads(MC.read_member(t, t.getinfo('CONTRIBUTION.json'), MC.MAX_FILE)).get('game', '')) != manifest['game']:
                raise ValueError('the toolkit zip is for another game than the pack')
    except (ValueError, KeyError, OSError, zipfile.BadZipFile) as e:
        print('reference pack refused: %s' % e)
        return 1
    print('game %s, belongs to toolkit zip %s (MD5 %s)' % (manifest['game'], manifest.get('toolkit_zip'), manifest.get('toolkit_zip_md5')))
    for target, name, state, size, what, _ in out:
        if state == 'held':
            print('  held  %s  (%d bytes, %s): a recording, not written; give --recordings DIR or set NEXCLASH_RECORDINGS'
                  % (name[len('files/'):], size, what))
            continue
        where = a.into if not target.lower().endswith('.rzx') else a.recordings
        print('  %-5s %s%s  (%d bytes, %s)' % ('write' if state == 'new' else 'same', '' if where == a.into else '[recordings] ',
                                              os.path.relpath(target, where).replace(os.sep, '/'), size, what))
    if a.apply:
        with zipfile.ZipFile(a.pack) as z:
            apply(z, out)
        print('written: %d file(s); nothing committed.' % sum(o[2] == 'new' for o in out))
    else:
        print('dry run: nothing written (add --apply).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
