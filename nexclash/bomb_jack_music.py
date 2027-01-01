"""Bomb Jack, "Atari ST music": the seven tunes of the Atari ST version (Janko Mrsic Flogel, 1988) on the Next's AY; the game's own effects stay
on the beeper.

The music is not in this repository. NEXCLASH_MUSIC names a folder with bomb_jack_st.ymt, the kept trace of the SNDH archive's Bombjack.sndh; it is
made once, with psgplay (github.com/frno7/psgplay, 6f1c39f, its --trace limited to the --track it is given):

    python3 -m nexclash.bomb_jack_music trace PSGPLAY Bombjack.sndh FOLDER/bomb_jack_st.ymt

Each tune goes round from its first frame: 14 registers a frame, packed as 14 columns; the player (asm/bomb_jack_music.asm) unpacks a tune when it
begins. Without the folder the build has no such line."""
import hashlib
import json
import os
import struct
import subprocess
import tempfile

TOGGLE = 'Atari ST music'
SNDH_MD5 = '3073b25b3655ac1b5adfb38dd2b72420'
FILE, MAGIC = 'bomb_jack_st.ymt', b'YMT1'
FRAMES = 1150                                           # traced of each: every tune at least twice
ROUND = {1: 417, 2: 257, 3: 489, 4: 513, 5: 513, 6: 249, 7: 513}         # its frames, then the first again: the file's own FRMS and one more
# Which tune plays where. The file does not say, and this order is the patch's own: the five that go round without a rest are the places', the two that
# end in one the menus' and GAME OVER's
PLACES = (2, 3, 4, 5, 7)                                # pyramids, temple, castle, city by day, city at night
OWN, OVER = 1, 6                                        # menu, high scores, names, bonus; GAME OVER
REGS = 14
FPS = 50
CLOCK = 1750000 / 2002653                               # the Next's 28 MHz / 16 against the ST's 8,010,613 Hz / 4: every period, tone, noise and envelope
WRITES = {'plo_a': 0, 'phi_a': 1, 'plo_b': 2, 'phi_b': 3, 'plo_c': 4, 'phi_c': 5, 'noise': 6, 'iomix': 7, 'level_a': 8, 'level_b': 9, 'level_c': 10,
          'plo_env': 11, 'phi_env': 12, 'shape': 13}         # the registers as psgplay's trace names them
BANK = 14                                               # pages 28, the player with the packed tunes, and 29, the tune that plays
# sites: the original's bytes, the way in, CALL or JP. asm/bomb_jack_music.asm has them in the same order
SITES = {0xC38C: ('f3f5e5', 's_play', 0xC3), 0xC357: ('01dc82', 's_wait', 0xCD), 0xC45F: ('01dc82', 's_wait', 0xCD), 0xC494: ('01dc82', 's_wait', 0xCD),
         0xC35F: ('2d20f5', 's_turn', 0xCD), 0xC467: ('2d20f5', 's_turn', 0xCD), 0xC49C: ('2d20f5', 's_turn', 0xCD), 0xED02: ('016e00', 's_bon', 0xCD),
         0xED0B: ('78b120', 's_cyc', 0xC3), 0xC37C: ('218eee', 's_quit', 0xCD), 0xE765: ('21fbf1', 's_new', 0xCD), 0xE7CD: ('ed56fb', 's_menu', 0xCD)}
INT = (0x0038, 'f5e52a785c')                            # the ROM's interrupt routine: from the first menu on its first three bytes go to the way in, which does these five


def folder():
    p = os.environ.get('NEXCLASH_MUSIC')
    return p if p and os.path.exists(os.path.join(p, FILE)) else None


def make_trace(psgplay, sndh, out):
    """All tunes -> one file: sixteen bytes a frame (rows_of)"""
    with open(sndh, 'rb') as f:
        raw = f.read()
    if hashlib.md5(raw).hexdigest() != SNDH_MD5:
        raise ValueError('not the SNDH archive\'s Bombjack.sndh (MD5 %s)' % SNDH_MD5)
    head, blob = {}, b''
    for k in ROUND:
        with tempfile.TemporaryDirectory() as d:
            t = os.path.join(d, 't.txt')
            subprocess.run([str(psgplay), '--trace=psg,mfp,wch,irq', '--length=%d' % (FRAMES // FPS + 2), '-t', str(k), '--trace-output=%s' % t, str(sndh)],
                           check=True)
            with open(t) as f:
                rows = rows_of(f, FRAMES)
        head[k] = [len(blob), FRAMES]
        blob += b''.join(rows)
    h = json.dumps(head).encode()
    with open(out, 'wb') as f:
        f.write(MAGIC + struct.pack('<I', len(h)) + h + blob)


def rows_of(text, frames):
    """psgplay's trace -> behind each of the first play calls the registers 0 to 13, 13 as 255 where it is not written (each write starts the
    envelope anew), and two zeros"""
    state, rows, calls, shape = [0] * 16, [], 0, False
    for line in text:
        f = line.split()
        if len(f) < 4:
            continue
        if f[0] == 'wch' and f[-1] == 'play':
            if calls:
                rows.append(bytes(state[:13] + [state[13] if shape else 255, 0, 0]))
            if len(rows) == frames:
                return rows
            calls, shape = calls + 1, False
        elif f[0] == 'psg' and f[3] == 'wr' and f[-1] in WRITES:
            k = WRITES[f[-1]]
            state[k], shape = int(f[5][:2], 16) if f[4] == 'u16' else int(f[5], 16), shape or k == 13
        elif f[0] == 'mfp' and f[3] == 'wr' and f[-1] == 'tacr' and calls and int(f[5], 16):
            raise ValueError('frame %d starts timer A: a sampled drum, which this player has not' % len(rows))
    raise ValueError('%d frames traced, %d wanted' % (len(rows), frames))


def to_ay(row):
    """A frame of the trace -> the Next's registers 0 to 13: the periods for its clock, the mixer, volumes and shape as they are"""
    def period(p, most):
        return max(1, min(most, round(p * CLOCK))) if p else 0
    a = bytearray(row[:REGS])
    for lo, hi, most in ((0, 1, 4095), (2, 3, 4095), (4, 5, 4095), (11, 12, 65535)):
        p = period(row[lo] | (row[hi] & (255 if hi == 12 else 15)) << 8, most)
        a[lo], a[hi] = p & 255, p >> 8
    a[6], a[7] = period(row[6] & 31, 31), row[7] & 63
    a[8:11] = bytes(v & 31 for v in row[8:11])
    a[13] = 255 if row[13] == 255 else row[13] & 15
    return bytes(a)


def load(path):
    """The kept trace -> {tune: its frames, 16 bytes each}"""
    with open(path, 'rb') as f:
        raw = f.read()
    if raw[:4] != MAGIC:
        raise ValueError('%s: not a trace of this module' % path)
    n = 8 + struct.unpack_from('<I', raw, 4)[0]
    return {int(k): [raw[n + at + 16 * i:n + at + 16 * i + 16] for i in range(m)] for k, (at, m) in json.loads(raw[8:n]).items()}


class Music:
    """The tunes as the Next's registers, one round each, and the player's page with them"""

    def __init__(self, path):
        self.rows = {}
        for k, fr in load(path).items():
            n = ROUND[k]
            if any(fr[i] != fr[i + n] for i in range(len(fr) - n)):
                raise ValueError('tune %d does not go round after %d frames' % (k, n))
            self.rows[k] = [to_ay(r) for r in fr[:n]]
        if set(self.rows) != set(ROUND) or not {*PLACES, OWN, OVER} <= set(ROUND):
            raise ValueError('the tunes and their places do not go together')

    def page(self, syms, code):
        """The player's 8K page: its code, the table of places, each tune's frames and where it is, the packed tunes"""
        from . import nxc, nxcout
        nxc.ZX0_DIR = nxcout.zx0_dir()
        page, at = bytearray(code), len(code)
        page[syms['m_places']:syms['m_places'] + 7] = bytes((*PLACES, OWN, OVER))
        for k in ROUND:
            raw = b''.join(bytes(r[i] for r in self.rows[k]) for i in range(REGS))
            if len(raw) > 8192:
                raise ValueError('tune %d is longer than its page' % k)
            e = syms['tunes'] + 4 * (k - 1)
            page[e:e + 4] = struct.pack('<HH', ROUND[k], at)
            packed = nxc.zx0(raw)
            page += packed
            at += len(packed)
        if at > 8192:
            raise ValueError('the tunes do not fit behind the player')
        return bytes(page.ljust(8192, b'\0'))


def main(argv):
    if argv[:1] != ['trace'] or len(argv) != 4:
        raise SystemExit(__doc__)
    make_trace(*argv[1:])


if __name__ == '__main__':
    import sys
    main(sys.argv[1:])
