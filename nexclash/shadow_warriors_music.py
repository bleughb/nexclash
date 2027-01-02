"""Shadow Warriors, "Atari ST music": the tunes of the Atari ST version (Matt Furniss) on the Next's second AY; the game's own effects stay on the first.

The music is not in this repository. NEXCLASH_MUSIC names a folder with shadow_warriors_st.ymt, the kept trace of the SNDH archive's
Shadow_Warriors.sndh; it is made once, with psgplay (nexclash/ymtune.py):

    python3 -m nexclash.shadow_warriors_music trace PSGPLAY Shadow_Warriors.sndh FOLDER/shadow_warriors_st.ymt

The build cuts each tune into what is played once and what goes round, note for note, packs that and lays it behind the player's page
(asm/shadow_warriors_music.asm). In the build it lies in three pages that are empty at the start; the first load of a round takes it to its places.
Without the folder the build has no such line. Which tune plays where: games/shadow_warriors.md."""
import hashlib
import json
import os
import struct

from . import ymtune

TOGGLE = 'Atari ST music'
SNDH_MD5 = '585d573ea2214c0e2f77ac6d143598ac'           # Shadow_Warriors.sndh of the SNDH archive: 15 tunes
FILE, MAGIC = 'shadow_warriors_st.ymt', b'YMT1'
PAGE, SLOT1 = 0x2000, 0x2000                            # not-address: a Next memory page; where the player has a tune's page
PART = 2 + 3 * len(ymtune.STREAM_BYTES)                 # a part's record: its frames, then each stream's page and address
ONCE = 0xFF
# tune: (what goes round: its first frame and its length; None: once, till it is silent)
TUNES = {1: (4, 6080), 2: None, 3: (388, 3840), 4: (452, 1920), 5: None, 6: (4, 2688), 7: (2020, 1152), 8: (4, 1740), 9: (4, 1920), 10: (4, 2240), 11: (644, 2240),
         12: (237, 102), 13: None, 15: (362, 360)}      # 14 has no place in the game
WHERE = {1: 'title', 2: 'GET READY', 3: 'round 1', 4: 'last enemy of rounds 1 and 4', 5: 'round clear', 6: 'round 2', 7: 'last enemy of rounds 2 and 5', 8: 'round 3',
         9: 'last enemy of round 3, round 6', 10: 'round 5', 11: 'round 4', 12: 'continue', 13: 'game over', 15: 'the end'}


def folder():
    p = os.environ.get('NEXCLASH_MUSIC')
    return p if p and os.path.exists(os.path.join(p, FILE)) else None


def make_trace(psgplay, sndh, out):
    """All tunes, twice as long as the file says they are: what goes round is there twice"""
    with open(sndh, 'rb') as f:
        raw = f.read()
    if hashlib.md5(raw).hexdigest() != SNDH_MD5:
        raise ValueError('not the SNDH archive\'s Shadow_Warriors.sndh (MD5 %s)' % SNDH_MD5)
    head, blob = {}, bytearray()
    for k, n in enumerate(ymtune.frms(raw), 1):
        rows = ymtune.trace(psgplay, sndh, k, 2 * max(n, 400))
        head[k] = [len(blob), len(rows)]
        blob += b''.join(rows)
    h = json.dumps(head).encode()
    with open(out, 'wb') as f:
        f.write(MAGIC + struct.pack('<I', len(h)) + h + blob)


def load(path):
    """The kept trace -> {tune: rows of 14 registers}"""
    with open(path, 'rb') as f:
        raw = f.read()
    if raw[:4] != MAGIC:
        raise ValueError('%s: not a trace of this module' % path)
    n = 8 + struct.unpack_from('<I', raw, 4)[0]
    return {int(k): [raw[n + at + 14 * i:n + at + 14 * i + 14] for i in range(m)] for k, (at, m) in json.loads(raw[8:n]).items()}


def parts(rows, way):
    """A tune -> (its parts, each a list of frames for the Next, the part to go on with or ONCE)"""
    ay = ymtune.ym_to_ay(rows)
    if way is None:
        loud = [i for i, a in enumerate(ay) if any(a[8:11])]
        return [ymtune.canon(ay[:loud[-1] + 2])], ONCE
    s, p = way
    if not ymtune.loops(ay, s, p):
        raise ValueError('frames %d to %d do not go round' % (s, s + p))
    ay = ymtune.canon(ay)
    return ([ymtune.canon(ay[:s])] if s else []) + [ay[s:s + p]], 1 if s else 0


class Music:
    """The tunes, packed; expect(tune): the frames the second AY is to have, for the checks"""

    def __init__(self, path):
        rows = load(path)
        self.parts, self.packed = {}, {}
        for k, way in TUNES.items():
            self.parts[k] = parts(rows[k], way)
            self.packed[k] = [[ymtune.lz_encode(s) for s in ymtune.streams(p)] for p in self.parts[k][0]]

    def frame(self, tune, n):
        """Registers 0 to 10 in the tune's frame n; None behind the end of one that plays once"""
        ps, on = self.parts[tune]
        for p in ps:
            if n < len(p):
                return p[n]
            n -= len(p)
        return None if on == ONCE else ps[on][n % len(ps[on])]

    def pages(self, y, player):
        """-> (the three pages, {what: bytes})"""
        at, base = y['MU_TUNES'], len(player)
        if base != at or y['mu_end'] != at:
            raise ValueError('the player ends at %04X, its tables begin at %04X' % (base, at))
        records = {}
        end = at + 2 * max(TUNES)
        for k in TUNES:
            records[k] = end
            end += 1 + PART * len(self.packed[k])
        free, out = [[y['PG_MUS'], end], [y['PG_DATA'], 0], [y['PG_DATA'] + 1, 0]], [bytearray(PAGE) for _ in range(3)]
        out[0][:base] = player
        place = {}
        jobs = sorted(((len(s), k, i, j) for k, ps in self.packed.items() for i, p in enumerate(ps) for j, s in enumerate(p)), reverse=True)
        for n, k, i, j in jobs:
            fits = [f for f in range(3) if free[f][1] + n <= PAGE]
            if not fits:
                raise ValueError('the tunes do not fit in three pages')
            f = max(fits, key=lambda q: free[q][1])
            page, a = free[f]
            out[f][a:a + n] = self.packed[k][i][j]
            place[k, i, j], free[f][1] = (page, SLOT1 + a), a + n
        for k, r in records.items():
            out[0][at + 2 * (k - 1):at + 2 * k] = r.to_bytes(2, 'little')
            b = bytes([self.parts[k][1]]) + b''.join(len(p).to_bytes(2, 'little') + b''.join(bytes([g]) + a.to_bytes(2, 'little') for g, a in (place[k, i, j] for j in range(7)))
                                                     for i, p in enumerate(self.parts[k][0]))
            out[0][r:r + len(b)] = b
        return [bytes(p) for p in out], {'tunes': sum(n for n, *_ in jobs), 'free': [PAGE - f[1] for f in free]}


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 5 and sys.argv[1] == 'trace':
        make_trace(*sys.argv[2:])
    else:
        sys.exit(__doc__)
