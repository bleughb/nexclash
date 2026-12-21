"""Recording proof: does a person's recording hold the file to process? By content only, never by file name.

    prove(file_path, rzx_path) -> {'hit', 'total', 'need', 'ratio', 'ok', 'line'}
    python -m nexclash.recproof FILE RECORDING      one line; exit 0 proved, 1 not proved, 2 unreadable

The file to process is cut into 256-byte chunks (a snapshot: its RAM from 0x5B00 up, the 64K view; a tape: every data
block of 256 bytes or more, flag and checksum bytes left out). A chunk with 8 distinct byte values or fewer (fill, blank
screen, zero runs) is left out: it would be found anywhere. The recording's own start snapshot (its first snapshot block)
gives the RAM searched: 0x4000-0xFFFF plus every 128K RAM bank. The proof holds when at least `need` chunks are found:
MIN_CHUNKS, or half the chunks for a small file (at least MIN_SMALL). A recording made on another release (another
publisher's dump, a per-part load of a 128K file) shares only loader and font chunks: seen 9 to 10 of about 150.

Stage A0 (tools/runner.py) runs it before the survey. A failed proof drops the recording and the machine plays the file to
process instead (never an owner question). It reads only the two files given; it looks for nothing else.
"""
import os
import sys
import tempfile

CHUNK = 256
MIN_DISTINCT = 9            # byte values a chunk needs to count (8 or fewer: fill or blank, found anywhere)
MIN_CHUNKS = 64             # chunks of the file found in the recording's start RAM for a proof
MIN_SMALL = 8               # a small file (under 2 * MIN_CHUNKS chunks) needs half its chunks, at least this many
SNAPSHOTS = ('.z80', '.sna', '.szx')
TAPES = ('.tap', '.tzx')


def chunks(data):
    """The 256-byte chunks of data (aligned, the tail left out) with more than 8 distinct byte values."""
    data = bytes(data)
    return [data[k:k + CHUNK] for k in range(0, len(data) - CHUNK + 1, CHUNK) if len(set(data[k:k + CHUNK])) >= MIN_DISTINCT]


def _memory(path):
    from skoolkit.snapshot import Snapshot
    return Snapshot.get(path).memory


def snapshot_ram(path):
    """The RAM a snapshot holds: 0x4000-0xFFFF (the paged-in view) and, for 128K, every RAM bank after it."""
    m = _memory(path)
    ram = bytes(m[0x4000:0x10000])
    banks = getattr(m, 'banks', None)
    if banks:
        ram += b''.join(bytes(b) for b in banks if b is not None)
    return ram


def file_chunks(path):
    """The chunks of the file to process: a snapshot by its RAM from 0x5B00 (past the screen and system variables), a tape by
    its data blocks. The format is read from the content first (a TZX signature), then the extension."""
    head = open(path, 'rb').read(8)
    if head.startswith(b'ZXTape!') or path.lower().endswith(TAPES):
        from .tapeclass import read_blocks
        _, blocks, _ = read_blocks(open(path, 'rb').read())
        return [c for _, blk in blocks if len(blk) >= CHUNK for c in chunks(blk[1:-1])]
    return chunks(bytes(_memory(path)[0x5B00:0x10000]))


def need(total):
    return MIN_CHUNKS if total >= 2 * MIN_CHUNKS else max(MIN_SMALL, (total + 1) // 2)


def recording_ram(rzx_path):
    from . import rzx as rzxmod
    with tempfile.TemporaryDirectory() as td:
        out, ext = rzxmod.extract(rzx_path, os.path.join(td, 'start'), 0)
        os.rename(out, out + '.' + ext)
        return snapshot_ram(out + '.' + ext)


def prove(file_path, rzx_path):
    """-> {'hit', 'total', 'need', 'ratio', 'ok', 'line'}. Raises ValueError / OSError when either file cannot be read."""
    cs = file_chunks(file_path)
    ram = recording_ram(rzx_path)
    hit = sum(1 for c in cs if c in ram)
    n = need(len(cs))
    ratio = hit / len(cs) if cs else 0.0
    ok = bool(cs) and hit >= n
    line = ('%d/%d chunks of %s in the recording\'s start RAM (%.0f%%; needs %d): %s' % (
        hit, len(cs), os.path.basename(file_path), 100 * ratio, n,
        'proved, the recording holds the file to process' if ok else 'NOT proved, the recording is of another release'))
    return {'hit': hit, 'total': len(cs), 'need': n, 'ratio': round(ratio, 3), 'ok': ok, 'line': line}


def selfcheck():
    """Planted files only: a recording of the file proves; one of another release does not; a blank file proves nothing."""
    import random
    from skoolkit.snapshot import write_snapshot
    from . import rzx as rzxmod
    bad = []
    rnd = random.Random(7)
    with tempfile.TemporaryDirectory() as t:
        def z80(name, ram):
            write_snapshot(os.path.join(t, name), list(ram), ['PC=32768', 'SP=65000'], [])
            return os.path.join(t, name)

        def rec(name, snap):
            p = os.path.join(t, name)
            rzxmod.write_rzx(p, [(open(snap, 'rb').read(), [(100, [])])])
            return p
        game = bytearray(0xC000)
        game[0x1B00:] = bytes(rnd.randrange(256) for _ in range(0xC000 - 0x1B00))
        other = bytearray(game)
        other[0x1B00:0xA000] = bytes(rnd.randrange(256) for _ in range(0xA000 - 0x1B00))    # same tail (font, loader), new code
        played = bytearray(game)
        played[0x6000:0x6400] = bytes(rnd.randrange(256) for _ in range(0x400))           # a few variables moved on in play
        f = z80('file.z80', game)
        r_same, r_other = rec('same.rzx', z80('played.z80', played)), rec('other.rzx', z80('other.z80', other))
        a, b = prove(f, r_same), prove(f, r_other)
        if not (a['ok'] and a['hit'] >= MIN_CHUNKS and a['total'] == 165):
            bad.append('recproof: a recording of the file was not proved: %s' % a['line'])
        if b['ok'] or b['hit'] >= MIN_CHUNKS:
            bad.append('recproof: a recording of another release was proved: %s' % b['line'])
        c = prove(z80('blank.z80', bytearray(0xC000)), r_same)
        if c['ok'] or c['total']:
            bad.append('recproof: a blank file proved something: %s' % c['line'])
        tap = os.path.join(t, 'file.tap')                           # a tape: its data block's chunks, flag and checksum left out
        body = bytes([0xFF]) + bytes(game[0x1B00:0x5B00]) + bytes([0])
        open(tap, 'wb').write(len(body).to_bytes(2, 'little') + body)
        d = prove(tap, r_same)
        if not (d['ok'] and d['total'] == 64):
            bad.append('recproof: a tape of the file was not proved: %s' % d['line'])
        if need(10) != MIN_SMALL or need(40) != 20 or need(500) != MIN_CHUNKS:
            bad.append('recproof: the small-file rule is wrong')
    return bad


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    if a == ['--selfcheck']:
        bad = selfcheck()
        print('\n'.join(bad) or 'recproof selfcheck: PASS')
        return 1 if bad else 0
    if len(a) != 2:
        print(__doc__.split('\n\n')[0])
        return 2
    try:
        r = prove(a[0], a[1])
    except (OSError, ValueError, IndexError) as e:
        print('recproof: cannot read: %s' % e)
        return 2
    print(r['line'])
    return 0 if r['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
