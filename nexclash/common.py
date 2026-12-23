"""Common files: inputs several games or tools share, kept once in bleughb/specnext reference/_common/
(copyrighted: never in this repo). common_file(name) -> the path, MD5-checked, or a download-and-place error.

Resolution: an explicit override (the file's own env var or CLI flag, passed in), else
<reference>/_common/<name>, <reference> = $NEXCLASH_REFERENCE, else ../specnext/reference beside this repo.
Large shared files (the NextZXOS card image, JNext) are never in specnext: their own env vars only
(NEXCLASH_JNEXT_CARD, NEXCLASH_JNEXT; docs/CHECKS.md)."""
import hashlib
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The owner's pace minimum, 2026-12-22: "Change that pace, 0.96 should be the minimum, flat." Converted / original, compared
# unrounded (0.9599 fails). The one place: every module takes it from here (tools/bulkmode.py selfcheck).
PACE_MIN = 0.96

# name -> (md5, size, where to get it)
FILES = {
    'enNextZX.rom': ('8c34d957fb2cbbd0be423cea3b370fd5', 65536,
                     "the NextZXOS distribution SD card, /MACHINES/NEXT/enNextZX.rom (specnext.com, System/Next "
                     "distribution; or copy it from your own Next's card)"),
}


class CommonFileError(FileNotFoundError):
    pass


def reference_dir():
    """The reference folder, resolved one way: $NEXCLASH_REFERENCE, else ../specnext/reference beside the repo."""
    return os.path.abspath(os.environ.get('NEXCLASH_REFERENCE') or os.path.join(ROOT, '..', 'specnext', 'reference'))


def recordings_dir():
    """The owner's local recordings folder ($NEXCLASH_RECORDINGS), or None. Recordings never go in a repository (storage,
    owner 2026-12-19): it mirrors the reference layout, <folder>/<file> as the record's path names it."""
    d = os.environ.get('NEXCLASH_RECORDINGS')
    return os.path.abspath(d) if d else None


def input_file(path, src):
    """A record input's file: the reference folder src first; a recording (.rzx) not there, then recordings_dir()."""
    p = os.path.join(src or '', path or '')
    if path and not os.path.isfile(p) and path.lower().endswith('.rzx') and recordings_dir():
        q = os.path.join(recordings_dir(), *path.split('/'))
        if os.path.isfile(q):
            return q
    return p


def reference_dirs():
    """Every folder a reference file may live in, in search order: reference_dir(), then (older layouts) <repo>/reference
    and ../specnext/reference beside the repo; duplicates dropped."""
    out = []
    for d in (reference_dir(), os.path.join(ROOT, 'reference'), os.path.abspath(os.path.join(ROOT, '..', 'specnext', 'reference'))):
        if d not in out:
            out.append(d)
    return out


def find_reference(*parts):
    """The first existing file <folder>/<parts...> over reference_dirs(), else None."""
    for d in reference_dirs():
        p = os.path.join(d, *parts)
        if os.path.isfile(p):
            return p
    return None


def common_path(name):
    """Where the common file belongs: <reference>/_common/<name> (it may not exist)."""
    return os.path.join(reference_dir(), '_common', name)


def _md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def common_file(name, override=None):
    """-> path of common file `name`: `override` (an env var or flag value the caller read) as given, else the
    _common copy, MD5-checked against FILES. Missing or wrong MD5 -> CommonFileError saying where to get it and
    where to place it."""
    if override:
        if not os.path.isfile(override):
            raise CommonFileError('%s: no such file (given for %s)' % (override, name))
        return override
    md5, size, src = FILES[name]
    p = common_path(name)
    if not os.path.isfile(p):
        raise CommonFileError('%s is missing (MD5 %s, %d bytes): get it from %s and place it at %s'
                              % (name, md5, size, src, p))
    got = _md5(p)
    if got != md5:
        raise CommonFileError('%s at %s has MD5 %s, want %s: get the right one from %s and place it there'
                              % (name, p, got, md5, src))
    return p


def find(name, md5=None):
    """The _common copy of `name` when it exists and (md5 given) matches, else None; never raises."""
    p = common_path(name)
    if os.path.isfile(p) and (md5 is None or _md5(p) == md5):
        return p
    return None
