"""Pang, "Atari ST music": the tunes of the Atari ST version (Tony Williams) on the Next's second AY in place of the game's own; its effects stay
on the first.

The music is not in this repository. NEXCLASH_MUSIC names a folder with pang_st.ymt, the kept trace of the SNDH archive's Pang.sndh; it is made once,
with psgplay (nexclash/ymtune.py):

    python3 -m nexclash.pang_music trace PSGPLAY Pang.sndh FOLDER/pang_st.ymt

The build cuts each tune into what is played once and what goes round, packs that and lays it behind the player's page (asm/pang_music.asm,
asm/lib/ymplay.asm). Without the folder the build has no such line. Which tune plays where: games/pang.md."""
import hashlib
import json
import os
import struct

from . import ymtune

TOGGLE = 'Atari ST music'
SNDH_MD5 = 'fd72af80f663b8c30d0eb6c4cd6728be'           # Pang.sndh of the SNDH archive: 17 tunes, in the order of the 128K game's
FILE, MAGIC = 'pang_st.ymt', b'YMT1'
PAGE, SLOT1 = 0x2000, 0x2000                            # not-address: a Next memory page; where the player has a tune's page
PART = 2 + 3 * len(ymtune.STREAM_BYTES)                 # a part's record: its frames, then each stream's page and address
ONCE = 0xFF
# tune: (what goes round: its first frame and its length; None: once, till it is silent)
TUNES = {1: (0, 1728), 2: (0, 1536), 3: (0, 2560), 4: (0, 2304), 5: (0, 2304), 6: (0, 512), 7: None, 8: (0, 768), 9: None, 10: (0, 9216), 11: None, 12: (30, 3840),      # not-address: a tune's frames
         13: (0, 3456), 14: (0, 1536), 15: (0, 1536), 16: (0, 7987), 17: (0, 1920)}
# These two do not go round as a whole: a channel of 10 every 1,584 frames, one every 2,304, one every 1,536; 16 is not heard that long (the last 50 seconds
# of a stage have tune 5). Here they begin anew behind so many frames
CUT = (10, 16)
PLACES = (1, 2, 3, 4, 5, 8, 12, 13, 14, 15, 16, 17, 2, 5, 9, 15, 17)         # the game's own table at 0xC1C2 of bank 4: a place's tune, three stages each
MAYA = 14                                               # stages 43 to 45
# Ours, not the game's, and the only such place: the table has 9 at MAYA, the jingle of GAME OVER, which ends after 5 seconds and would leave the place silent up to
# the last 50. (The game never comes to that entry, so nobody heard it.) 6 has no place in the game and goes round. Without this entry MAYA has the table's 9
OURS = {MAYA: 6}
MAP, BONUS, HURRY, OVER, TITLE = 7, 11, 5, 9, 10


def place_tune(stage):
    """The tune of the stage 0 to 50. Hit as the last balls go, the game plays on with 51 in the place it was in, and shows that place's name"""
    k = min(stage // 3, len(PLACES) - 1)
    return OURS.get(k, PLACES[k])


def folder():
    p = os.environ.get('NEXCLASH_MUSIC')
    return p if p and os.path.exists(os.path.join(p, FILE)) else None


def make_trace(psgplay, sndh, out):
    """All tunes, so long that what goes round is there twice"""
    with open(sndh, 'rb') as f:
        raw = f.read()
    if hashlib.md5(raw).hexdigest() != SNDH_MD5:
        raise ValueError('not the SNDH archive\'s Pang.sndh (MD5 %s)' % SNDH_MD5)
    head, blob = {}, bytearray()
    for k, n in enumerate(ymtune.frms(raw), 1):
        way = TUNES.get(k)
        rows = ymtune.trace(psgplay, sndh, k, sum(way) + (0 if k in CUT else way[1]) + 260 if way else 2 * max(n, 400))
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


def parts(tune, rows, way):
    """A tune -> (its parts, each a list of frames for the Next, the part to go on with or ONCE)"""
    ay = ymtune.ym_to_ay(rows)
    if way is None:
        loud = [i for i, a in enumerate(ay) if any(a[8 + c] and a[7] >> c & 9 != 9 for c in range(3))]       # a volume without tone and noise is none
        return [ymtune.canon(ay[:loud[-1] + 1]) + [bytes(ay[loud[-1]][:8]) + bytes(3)]], ONCE
    s, p = way
    if tune not in CUT and not ymtune.loops(ay, s, p):
        raise ValueError('tune %d: frames %d to %d do not go round' % (tune, s, s + p))
    ay = ymtune.canon(ay)
    return ([ay[:s]] if s else []) + [ay[s:s + p]], 1 if s else 0


class Music:
    """The tunes, packed; frame(tune, n): what the second AY is to have, for the checks"""

    def __init__(self, path):
        rows = load(path)
        self.parts, self.packed = {}, {}
        for k, way in TUNES.items():
            self.parts[k] = parts(k, rows[k], way)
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
        """-> (the pages from PG_MUS on, {what: bytes})"""
        at, count = y['YP_TUNES'], y['YP_RINGB'] - y['PG_MUS']
        if y['mu_end'] != at or len(player) != at:
            raise ValueError('the player ends at %04X, its tables begin at %04X' % (len(player), at))
        records, end = {}, at + 2 * max(TUNES)
        for k in TUNES:
            records[k] = end
            end += 1 + PART * len(self.packed[k])
        free, out = [[y['PG_MUS'] + n, 0] for n in range(count)], [bytearray(PAGE) for _ in range(count)]
        free[0][1] = end
        out[0][:at] = player
        a = y['mu_place']
        if player[a:a + len(PLACES)] != bytes(PLACES):
            raise ValueError('the player has another table of places')
        out[0][a:a + len(PLACES)] = bytes(place_tune(3 * k) for k in range(len(PLACES)))
        place = {}
        jobs = sorted(((len(s), k, i, j) for k, ps in self.packed.items() for i, p in enumerate(ps) for j, s in enumerate(p)), reverse=True)
        for n, k, i, j in jobs:
            fits = [f for f in range(count) if free[f][1] + n <= PAGE]
            if not fits:
                raise ValueError('the tunes do not fit in %d pages' % count)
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
