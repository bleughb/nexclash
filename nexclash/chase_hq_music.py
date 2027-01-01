"""Chase H.Q., "Atari ST music": five tunes by Ben Daglish on the Next's second AY (asm/chase_hq_music.asm).

The music is not in this repository. NEXCLASH_MUSIC names a folder with chase_hq_st.ymt, the kept trace of the SNDH archive's Chase_HQ.sndh; it is
made once, with psgplay (nexclash/ymtune.py):

    python3 -m nexclash.chase_hq_music trace PSGPLAY Chase_HQ.sndh FOLDER/chase_hq_st.ymt

Where the source plays which tune has not been looked at: the order is this version's own. The build packs the registers of all frames, sorted by
register, into one page; the start-up unpacks them into ten, so in play a frame costs eleven reads."""
import hashlib
import json
import os
import struct

from . import ymtune

SNDH_MD5 = '2fe62d5649954de85af5cbf2deff451e'           # Chase_HQ.sndh: 13 tunes, the last eight single effects
FILE, MAGIC = 'chase_hq_st.ymt', b'YMT1'
PAGE, ROWS, REGS = 0x2000, 744, 11
# the file's number, what it plays to here, frames. The file's tunes end; the title, the drive and the briefing go round here, so they are cut where
# their beat begins again: 128 steps of 7.2 frames, 44 bars of 76.8, 128 steps of 14.4. The other two end by themselves
TUNES = ((1, 'title, options, names', 922), (3, 'drive', 3380), (2, 'arrest', 332), (4, 'time is up', 724), (5, 'bonus, briefing, end', 1843))
LOUDER = 4                                              # steps of volume, 3 dB each: the file's loudest is 11, the AY has 15
FIRST = 1                                               # frame 0 of the trace is silence


def folder():
    p = os.environ.get('NEXCLASH_MUSIC')
    return p if p and os.path.exists(os.path.join(p, FILE)) else None


def make_trace(psgplay, sndh, out):
    with open(sndh, 'rb') as f:
        raw = f.read()
    if hashlib.md5(raw).hexdigest() != SNDH_MD5:
        raise ValueError('not the SNDH archive\'s Chase_HQ.sndh (MD5 %s)' % SNDH_MD5)
    head, blob = {}, bytearray()
    for k, _, n in TUNES:
        rows = ymtune.trace(psgplay, sndh, k, n + 200)
        head[k] = [len(blob), len(rows)]
        blob += b''.join(rows)
    h = json.dumps(head).encode()
    with open(out, 'wb') as f:
        f.write(MAGIC + struct.pack('<I', len(h)) + h + blob)


def load(path):
    """The kept trace -> {the file's number: rows of 14 registers}"""
    with open(path, 'rb') as f:
        raw = f.read()
    if raw[:4] != MAGIC:
        raise ValueError('%s: not a trace of this module' % path)
    n = 8 + struct.unpack_from('<I', raw, 4)[0]
    return {int(k): [raw[n + at + 14 * i:n + at + 14 * i + 14] for i in range(m)] for k, (at, m) in json.loads(raw[8:n]).items()}


def frames(path=None):
    """[a tune's frames, registers 0 to 10 of the second AY], in the order of TUNES"""
    rows = load(path or os.path.join(folder(), FILE))
    if max(x[c] for r in rows.values() for x in r for c in (8, 9, 10)) + LOUDER > 15:
        raise ValueError('a tune is too loud for %d steps more' % LOUDER)
    up = lambda x: x[:8] + bytes(v and v + LOUDER for v in x[8:11]) + x[11:]
    return [ymtune.canon(ymtune.ym_to_ay([up(x) for x in rows[k][FIRST:FIRST + n]])) for k, _, n in TUNES]


def pages(path=None):
    f = [x for t in frames(path) for x in t]
    return [b''.join(bytes(x[r] for x in f[i:i + ROWS]).ljust(ROWS, b'\0') for r in range(REGS)).ljust(PAGE, b'\0') for i in range(0, len(f), ROWS)]


def packed(syms, zx0, path=None):
    """What the start-up finds in its page: a word a page, how long its stream is, and the streams"""
    p = pages(path)
    if [n for _, _, n in TUNES] != [syms['T_LEN%d' % i] for i in range(1, 6)] or len(p) != syms['T_PAGES'] or ROWS != syms['T_ROWS']:
        raise ValueError('the player has other numbers for the tunes')
    z = [zx0(x) for x in p]
    b = struct.pack('<%dH' % len(z), *map(len, z)) + b''.join(z)
    if len(b) > PAGE:
        raise ValueError('the tunes take %d bytes, more than a page' % len(b))
    return b.ljust(PAGE, b'\0')


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 5 and sys.argv[1] == 'trace':
        make_trace(*sys.argv[2:])
    else:
        sys.exit(__doc__)
