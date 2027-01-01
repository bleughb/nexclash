"""Enduro Racer, "Atari ST music": the three tunes of the Atari ST version (David Whittaker) on the Next's second AY, in front of the
game's own sound: the crashes and beeps stay as they are, the engine is quiet (asm/enduro_racer_music.asm).

The music is not in this repository. NEXCLASH_MUSIC names a folder with enduro_racer_st.ymt, the kept trace of the SNDH archive's Enduro_Racer.sndh;
it is made once, with psgplay (nexclash/ymtune.py):

    python3 -m nexclash.enduro_racer_music trace PSGPLAY Enduro_Racer.sndh FOLDER/enduro_racer_st.ymt

The build packs each tune once round and lays it behind the player's page (asm/enduro_racer_music.asm): two pages, and two more for the player's
rings. Without the folder the build has no such line. Which tune plays where: games/enduro_racer.md."""
import hashlib
import json
import os
import struct

from . import ymtune

TOGGLE = 'Atari ST music'
SNDH_MD5 = 'bec85e9e2c73cee1cfdf18689aa0b29d'           # Enduro_Racer.sndh of the SNDH archive: 3 tunes
FILE, MAGIC = 'enduro_racer_st.ymt', b'YMT1'
PAGE, SLOT1 = 0x2000, 0x2000                            # not-address: a Next memory page; where the player has a tune's page
WHERE = {1: 'title, credits, menu', 2: 'race', 3: 'lap table, names'}
# frames once round. The third comes back note for note. The first does in its volumes and its notes, not in the phase of its slow bends; the second is
# a third of a frame longer than this, so its quick chords come back a step on: neither is to be heard where the player begins again
FRAMES = {1: 1680, 2: 8533, 3: 2560}
LOUDER = {1: 0, 2: 2, 3: 1}                             # steps of volume (3 dB each) on top, 15 at most: the race's tune has two voices, the title's three
# the game's own bytes with this line on: the engine's beeper loop runs on without a sound; what "AY sound" makes heard, the wheels off the road and the
# engine, is quieter on the first AY. Site, place in it, the bytes there, instead of them. None of them is one that another line changes
QUIET = (('local.sound.engine.flip', 1, '10', '00'), ('local.sound.skid', 1, '0b', '09'), ('local.sound.engine.volume', 1, '3864', 'mu_eng'))
TAIL = 400                                              # frames more in the trace, for the look at what comes behind


def folder():
    p = os.environ.get('NEXCLASH_MUSIC')
    return p if p and os.path.exists(os.path.join(p, FILE)) else None


def make_trace(psgplay, sndh, out):
    with open(sndh, 'rb') as f:
        raw = f.read()
    if hashlib.md5(raw).hexdigest() != SNDH_MD5:
        raise ValueError('not the SNDH archive\'s Enduro_Racer.sndh (MD5 %s)' % SNDH_MD5)
    head, blob = {}, bytearray()
    for k, n in FRAMES.items():
        rows = ymtune.trace(psgplay, sndh, k, n + TAIL)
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


def nearly(ay, n):
    """Behind n frames the tune begins again: the mixer and the volumes of the frames there are those of its start, or a step of a chord away"""
    tail = min(len(ay) - n, TAIL)
    return sum(ay[n + i][7:11] in [ay[j][7:11] for j in range(max(0, i - 1), i + 2)] for i in range(tail)) / tail


def louder(row, steps):
    """A frame with its three volumes up; what is silent stays so"""
    return bytes(min(15, v + steps) if i in (8, 9, 10) and 0 < v < 16 else v for i, v in enumerate(row))


class Music:
    """The tunes, packed, and the player for the two hooks' pages"""

    def __init__(self, profile, path=None, poke=None):
        """poke: [(label, bytes, others)], the first ones behind it, for the planted faults"""
        rows, h = load(path or os.path.join(folder(), FILE)), profile['music_hooks']
        self.y, self.player, self.stub = {k: int(v, 16) for k, v in h['syms'].items()}, bytearray(bytes.fromhex(h['player'])), bytearray(bytes.fromhex(h['stub']))
        for label, was, now in poke or ():
            b, a = (self.stub, self.y[label] - self.y['mu_stub']) if self.y[label] >= self.y['mu_stub'] else (self.player, self.y[label])
            i = b.index(was, a)
            if i - a > 200:
                raise ValueError('planted fault: %s is not behind %s' % (was.hex(), label))
            b[i:i + len(was)] = now
        self.tunes, self.packed, self.joins, self.quiet = {}, {}, {}, [
            (name, i, bytes.fromhex(old), self.y[new].to_bytes(2, 'little') if new in self.y else bytes.fromhex(new)) for name, i, old, new in QUIET]
        for k, n in FRAMES.items():
            ay = ymtune.ym_to_ay(rows[k])
            self.joins[k] = nearly(ay, n)
            if self.joins[k] < 0.75:
                raise ValueError('tune %d does not begin again behind %d frames' % (k, n))
            self.tunes[k] = ymtune.canon([louder(x, LOUDER[k]) for x in ay[:n]])
            self.packed[k] = [ymtune.lz_encode(s) for s in ymtune.streams(self.tunes[k])]
        self.banks, self.report = self._banks()

    def _banks(self):
        y = self.y
        if len(self.player) != y['mu_end']:
            raise ValueError('the player ends at %04X, its tables at %04X' % (len(self.player), y['mu_end']))
        out, free, place = [bytearray(PAGE), bytearray(PAGE)], [y['mu_end'], 0], {}
        out[0][:len(self.player)] = self.player
        jobs = sorted(((len(s), k, j) for k, ss in self.packed.items() for j, s in enumerate(ss)), reverse=True)
        for n, k, j in jobs:
            f = max((0, 1), key=lambda q: PAGE - free[q])
            if free[f] + n > PAGE:
                raise ValueError('the tunes do not fit in two pages')
            out[f][free[f]:free[f] + n] = self.packed[k][j]
            place[k, j], free[f] = ((y['PG_MUS'], y['PG_DATA'])[f], SLOT1 + free[f]), free[f] + n
        for k, tune in self.tunes.items():
            b = len(tune).to_bytes(2, 'little') + b''.join(bytes([g]) + a.to_bytes(2, 'little') for g, a in (place[k, j] for j in range(7)))
            at = y['mu_tunes'] + y['TUNE'] * (k - 1)
            out[0][at:at + len(b)] = b
        if (y['PG_MUS'], y['PG_DATA'], y['PG_RINGA'], y['PG_RINGB']) != (22, 23, 30, 31):
            raise ValueError('the player\'s pages are not those of the banks 11 and 15')
        return {11: bytes(out[0] + out[1]), 15: bytes(2 * PAGE)}, {'tunes': sum(j[0] for j in jobs), 'free': [PAGE - f for f in free]}

    def dress(self, page, syms, number):
        """A hooks' page (number) with the player's stub: its place, the jump to it, and what an interrupt puts on the debt"""
        y, page = self.y, bytearray(page)
        word = lambda v: v.to_bytes(2, 'little')
        entry, at = syms['h_isr_in'], y['mu_stub'] - PAGE
        first, cost = entry - PAGE, syms['isr_cost'] - PAGE
        if page[first] != 0x3A or any(page[at:at + len(self.stub)]) or page[cost - 5:cost - 2] != b'\xFE\x04\x30' or page[cost - 1] != 0x11 or page[cost + 1]:
            raise ValueError('the player does not find its places in page %d' % number)
        s = bytearray(self.stub)
        for name in ('mu_busy_at', 'mu_busy_2'):
            o = y[name] - y['mu_stub'] + 1
            s[o:o + 2] = page[first + 1:first + 3]
        s[y['mu_page_no'] - y['mu_stub'] + 1] = number
        o = y['mu_on'] - y['mu_stub'] + 1
        s[o:o + 2] = word(entry + 3)
        page[at:at + len(s)] = s
        page[first:first + 3] = b'\xC3' + word(y['mu_stub'])
        page[cost], page[cost - 4] = page[cost] + y['MU_COST'], y['MU_CAP']
        return bytes(page)

    def frame(self, tune, n):
        """Registers 0 to 10 of the second AY in the tune's frame n"""
        return self.tunes[tune][n % len(self.tunes[tune])]


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 5 and sys.argv[1] == 'trace':
        make_trace(*sys.argv[2:])
    else:
        sys.exit(__doc__)
