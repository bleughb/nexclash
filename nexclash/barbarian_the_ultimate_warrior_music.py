"""Barbarian, "Atari ST music": two tunes of the Atari ST version (Richard Joseph) on the Next's second AY; the game's effects stay on the beeper.

The music is not in this repository. NEXCLASH_MUSIC names a folder with barbarian_st.ymt, the kept trace of the SNDH archive's Barbarian.sndh; it is
made once, with psgplay (nexclash/ymtune.py):

    python3 -m nexclash.barbarian_the_ultimate_warrior_music trace PSGPLAY Barbarian.sndh FOLDER/barbarian_st.ymt

The build packs the tunes and lays them behind the player's page (asm/barbarian_the_ultimate_warrior_music.asm, asm/lib/ymplay.asm). Without the folder
the build has no such line. Which tune plays where: games/barbarian_the_ultimate_warrior.md."""
import hashlib
import json
import os
import struct

from . import ymtune

TOGGLE = 'Atari ST music'
SNDH_MD5 = '6edcaa628f401021741518a3ef0c59f1'           # Barbarian.sndh of the SNDH archive: 3 tunes, a hundred steps a second
FILE, MAGIC = 'barbarian_st.ymt', b'YMT1'
RATE = 100                                              # steps a second
PAGE, SLOT1 = 0x2000, 0x2000                            # not-address: a Next memory page; where the player has a tune's page
PART = 2 + 3 * len(ymtune.STREAM_BYTES)                 # a part's record: its steps, then each stream's page and address
FIGHT, MENU = 1, 2                                      # the player's numbers
# the player's number: (the archive's, its steps, does the ST go round there)
# The archive's third plays once, for 48 seconds; here it goes round, as the Spectrum's own tune does in its place. Its last beat is 33 steps before that, as
# its other beats are. The archive's second, seven seconds, is not used: nothing says where the ST plays it
TUNES = {FIGHT: (1, 21488, True), MENU: (3, 4785, False)}        # not-address: 21488 and 4785 are lengths in steps
MORE = 3000                                             # steps traced behind that: what goes round is there again


def folder():
    p = os.environ.get('NEXCLASH_MUSIC')
    return p if p and os.path.exists(os.path.join(p, FILE)) else None


def make_trace(psgplay, sndh, out):
    with open(sndh, 'rb') as f:
        raw = f.read()
    if hashlib.md5(raw).hexdigest() != SNDH_MD5:
        raise ValueError('not the SNDH archive\'s Barbarian.sndh (MD5 %s)' % SNDH_MD5)
    head, blob = {}, bytearray()
    for k, (sub, n, _) in TUNES.items():
        rows = ymtune.trace(psgplay, sndh, sub, n + MORE, fps=RATE)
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


class Music:
    """The tunes, packed; frame(tune, n): what the second AY is to have, for the checks"""

    def __init__(self, path):
        rows = load(path)
        self.steps, self.packed = {}, {}
        for k, (_, n, again) in TUNES.items():
            ay = ymtune.ym_to_ay(rows[k])
            if again and not all(ymtune.heard(a) == ymtune.heard(b) for a, b in zip(ay, ay[n:])):
                raise ValueError('tune %d does not go round after %d steps' % (k, n))
            if not again and any(a[8 + c] for a in ay[n:] for c in range(3)):
                raise ValueError('tune %d is not over after %d steps' % (k, n))
            self.steps[k] = ymtune.canon(ay[:n])
            self.packed[k] = [ymtune.lz_encode(s) for s in ymtune.streams(self.steps[k])]

    def frame(self, tune, n):
        """Registers 0 to 10 in the tune's step n"""
        return self.steps[tune][n % len(self.steps[tune])]

    def pages(self, y, player):
        """-> (the two pages from MUSPG on, bytes left in each)"""
        at = y['M_TUNES']
        if len(player) != at:
            raise ValueError('the player ends at %04X, its tables begin at %04X' % (len(player), at))
        records = {k: at + 2 * len(TUNES) + (1 + PART) * i for i, k in enumerate(sorted(TUNES))}
        free, out = [at + (2 + 1 + PART) * len(TUNES), 0], [bytearray(PAGE), bytearray(PAGE)]
        out[0][:at] = player
        place = {}
        for n, k, j in sorted(((len(s), k, j) for k, p in self.packed.items() for j, s in enumerate(p)), reverse=True):
            fits = [f for f in (0, 1) if free[f] + n <= PAGE]
            if not fits:
                raise ValueError('the tunes do not fit in two pages')
            f = max(fits, key=lambda q: free[q])
            out[f][free[f]:free[f] + n] = self.packed[k][j]
            place[k, j] = y['MUSPG'] + f, SLOT1 + free[f]
            free[f] += n
        for i, k in enumerate(sorted(TUNES)):
            out[0][at + 2 * i:at + 2 * i + 2] = records[k].to_bytes(2, 'little')
            b = b'\0' + len(self.steps[k]).to_bytes(2, 'little') + b''.join(bytes([g]) + a.to_bytes(2, 'little') for g, a in (place[k, j] for j in range(len(ymtune.STREAM_BYTES))))
            out[0][records[k]:records[k] + len(b)] = b
        return bytes(out[0]) + bytes(out[1]), [PAGE - f for f in free]


if __name__ == '__main__':
    import sys
    if len(sys.argv) != 5 or sys.argv[1] != 'trace':
        sys.exit(__doc__)
    make_trace(*sys.argv[2:])
