"""Rod-Land, "Atari ST music": the tunes of the Atari ST version (Andrew Taylor, 1991) on the Next's second AY; the game's effects stay on the first.

The 128K game has two tunes, on its pages; the ST version has the same two and seven more, which this game has no place for. Where the game has a
tune, the ST's of the same piece takes its place; in play, where the game has effects alone, the scenes have tunes as the arcade game has them.
Which are the game's own, which follow the arcade and which are our choice: PLACES here, games/rod_land.md.

The music is not in this repository. NEXCLASH_MUSIC names a folder with rod_land_st.ymt, the kept trace of the SNDH archive's Rodland.sndh; it is made
once, with psgplay (nexclash/ymtune.py):

    python3 -m nexclash.rod_land_music trace PSGPLAY Rodland.sndh FOLDER/rod_land_st.ymt

The build cuts each tune into what is played once and what goes round, packs that and lays it behind the player's page (asm/rod_land_music.asm,
asm/lib/ymplay.asm). Without the folder the build has no such line."""
import hashlib
import json
import os
import struct

from . import rod_land_art as art, ymtune

TOGGLE = 'Atari ST music'
WHAT = ('the tunes of the Atari ST version on the second AY: on the pages in place of the game\'s own, in play added; its effects stay on the first; '
        'silent in the pause')
SNDH_MD5 = '5db6083623a59ab178cab251cc035591'           # Rodland.sndh of the SNDH archive: nine tunes
FILE, MAGIC = 'rod_land_st.ymt', b'YMT1'
PAGE, SLOT1 = 0x2000, 0x2000                            # not-address: a Next memory page; where the player has a tune's page
BANKS = 45,                                             # its player and tunes. Its rings: the start-up's bank 10, once the game runs
PART = 2 + 3 * len(ymtune.STREAM_BYTES)                 # a part's record: its frames, then each stream's page and address
ONCE = 0xFF
LOUDER = 3                                              # steps of the chip's volume: the loudest note of the nine tunes is 12 of 15
# tune: (what goes round: its first frame and its length; None: once, till it is silent)
TUNES = {1: (23, 1536), 2: (383, 1536), 3: (0, 1536), 4: (0, 1152), 5: None, 6: (298, 2304), 7: None, 8: (191, 1728), 9: None}
TITLE, STORY, FIRST, ENDING, CLEAR, EXTRA = 4, 6, 7, 5, 3, 9
# the scenes' tunes. 1, 2 and 8 follow the arcade game (1 probably: scenes 3 and 5 to 10); 1 at scenes 1 and 2 and 4 from scene 22 on are ours
PLACES = {1: (1, 2, 3, 5, 6, 7, 8, 9, 10), 2: (11, 12, *range(14, 22)), 8: (4, 13, 30, 35), 4: (*range(22, 30), *range(31, 35))}
SCENES = 35


def scene_tune(scene):
    """The tune of scene 1 to 35"""
    return next(t for t, s in PLACES.items() if scene in s)


def folder():
    p = os.environ.get('NEXCLASH_MUSIC')
    return p if p and os.path.exists(os.path.join(p, FILE)) else None


def make_trace(psgplay, sndh, out):
    """All tunes, so long that what goes round is there twice"""
    with open(sndh, 'rb') as f:
        raw = f.read()
    if hashlib.md5(raw).hexdigest() != SNDH_MD5:
        raise ValueError('not the SNDH archive\'s Rodland.sndh (MD5 %s)' % SNDH_MD5)
    head, blob = {}, bytearray()
    for k, n in enumerate(ymtune.frms(raw), 1):
        way = TUNES[k]
        rows = ymtune.trace(psgplay, sndh, k, way[0] + 2 * way[1] + 10 if way else max(n + 100, 1200))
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
    ay = [a[:8] + bytes(v + LOUDER if v else 0 for v in a[8:11]) for a in ymtune.ym_to_ay(rows)]
    if way is None:
        loud = [i for i, a in enumerate(ay) if any(a[8 + c] and a[7] >> c & 9 != 9 for c in range(3))]       # a volume without tone and noise is none
        return [ymtune.canon(ay[:loud[-1] + 1]) + [bytes(ay[loud[-1]][:8]) + bytes(3)]], ONCE
    s, p = way
    if not ymtune.loops(ay, s, p):
        raise ValueError('tune %d: frames %d to %d do not go round' % (tune, s, s + p))
    ay = ymtune.canon(ay)
    return ([ay[:s]] if s else []) + [ay[s:s + p]], 1 if s else 0


class Music:
    """The tunes, packed; frame(tune, n): what the second AY is to have, for the checks"""

    def __init__(self, path):
        rows = load(path)
        self.parts = {k: parts(k, rows[k], way) for k, way in TUNES.items()}
        self.packed = {k: [[ymtune.lz_encode(s) for s in ymtune.streams(p)] for p in ps] for k, (ps, _) in self.parts.items()}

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
        at, count = y['YP_TUNES'], 2 * len(BANKS)
        if y['mu_end'] != at or len(player) != at:
            raise ValueError('the player ends at %04X, its tables begin at %04X' % (len(player), at))
        records, end = {}, at + 2 * max(TUNES)
        for k in TUNES:
            records[k] = end
            end += 1 + PART * len(self.packed[k])
        free, out = [[y['PG_MUS'] + n, 0] for n in range(count)], [bytearray(PAGE) for _ in range(count)]
        free[0][1] = end
        out[0][:at] = player
        a = y['mu_scenes']
        out[0][a:a + SCENES + 1] = bytes(scene_tune(min(s, SCENES)) for s in range(1, SCENES + 2))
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
            ps, on = self.parts[k]
            b = bytes([on])
            for i, p in enumerate(ps):
                b += len(p).to_bytes(2, 'little') + b''.join(bytes([g]) + a.to_bytes(2, 'little') for g, a in (place[k, i, j] for j in range(len(ymtune.STREAM_BYTES))))
            out[0][r:r + len(b)] = b
        return [bytes(p) for p in out], {'tunes': sum(n for n, *_ in jobs), 'free': [PAGE - f[1] for f in free]}


def syms(prof):
    return {k: int(v, 16) for k, v in prof['music_hooks']['syms'].items()}


def sites(prof):
    """[(bank, address there, bytes)] of the game's bytes the line changes"""
    y, S = syms(prof), art.S
    w = lambda t: y[t].to_bytes(2, 'little')
    CALL, JP, LDHL, JPNC = b'\xCD', b'\xC3', b'\x21', b'\xD2'          # not-address: instructions
    want = (('vector', LDHL, 'mu_isr'), ('write', JP, 'mu_write'), ('scene', CALL, 'mu_scene'), ('head', CALL, 'mu_head'), ('girls', CALL, 'mu_moved'),
            ('rows1', CALL, 'mu_rows1'), ('rows2', CALL, 'mu_rows2'), ('rows3', CALL, 'mu_rows3'), ('rows4', CALL, 'mu_rows4'), ('show', CALL, 'mu_show'), ('drive1', CALL, 'mu_drive'), ('drive2', CALL, 'mu_drive'), ('cells', CALL, 'mu_cells'), ('unpack', JPNC, 'mu_unpack'), ('draw1', CALL, 'mu_draw'),
            ('draw2', CALL, 'mu_draw'), ('panel', CALL, 'mu_panel'), ('row', CALL, 'mu_row'), ('key', CALL, 'mu_key'),
            ('pause', CALL, 'mu_pause'), ('extra', CALL, 'mu_extra'), ('extra.end', CALL, 'mu_xend'), ('clear', CALL, 'mu_clear'), ('story', CALL, 'mu_story'),
            ('ending', CALL, 'mu_ending'))
    put = [('local.music.at.' + n, op + w(t)) for n, op, t in want] + [('local.music.at.start', CALL + w('mu_start') + b'\0')]
    return [(2 if art.T.bank(n) is None else art.T.bank(n), S(n), b) for n, b in put]


def rom_code(prof):
    """[(address in the ROM copy, bytes)]: the ways in, and the look at the video line"""
    y = syms(prof)
    code = bytes.fromhex(prof['music_hooks']['mus_rom'])
    if y['MU_ROM'] + len(code) > y['MU_LAST']:
        raise ValueError('no room for the music\'s ways in')
    for h in ('hooks', 'painted_hooks'):
        rom, at = bytes.fromhex(prof[h]['rom']), y['HLIB_LINE'] - ROM_ORG
        if rom[at:at + 7] != LINE_BYTES or ROM_ORG + len(rom) + REGBLOCK > y['MU_ROM']:
            raise ValueError('%s: hlib_line is not at %04X, or the hooks reach the music\'s' % (h, y['HLIB_LINE']))
    return [(y['MU_ROM'], code), (y['HLIB_LINE'], b'\xC3' + y['mu_look'].to_bytes(2, 'little'))]


ROM_ORG = 0x2800                                        # not-address: where both sets of hooks begin in the ROM copy
REGBLOCK = 120                                          # not-address: what the start writes behind the hooks
LINE_BYTES = bytes.fromhex('013B243E1EED79')            # hlib_line: LD BC,0x243B / LD A,0x1E / OUT (C),A


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 5 and sys.argv[1] == 'trace':
        make_trace(*sys.argv[2:])
    else:
        sys.exit(__doc__)
