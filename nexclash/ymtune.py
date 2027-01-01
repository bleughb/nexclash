"""Tunes of a YM2149 machine for the Next's second AY: traced frames -> the Next's registers, exact loops, seven streams a part, a small LZ.

For a NEW engine whose menu offers another version's music (first user: shadow_warriors_music.py). A tune here is tone, noise and volume, one
frame of registers a play call: an envelope or a sampled drum is refused (turrican_2_music.py has a player for those, and its own copy of what is here).

    rows = trace(psgplay, sndh, subtune, frames)      the YM's registers 0 to 13 behind each play call (made once; a build reads the kept trace)
    ay = canon(ym_to_ay(rows))                        the Next's registers 0 to 10; what cannot be heard keeps its last value
    s, p = loop(ay)                                   frame s to s + p goes round for ever, note for note; None: no repeat in it
    enc = [lz_encode(x) for x in streams(ay[a:b])]    a part: three periods (steps), three volumes with their mixer bits, the noise

The LZ: token t < 0x80: t + 1 literal bytes follow. t >= 0x80: bits 3-6 = the length less 2 (15: one more byte, the length less 17), bits 0-2 and
the byte behind all this = the distance, 1 to 2,047. The player keeps a ring of 2K a stream; with YP_1K 1K: lz_encode(x, 1023).
"""
import struct
import subprocess
import tempfile
from pathlib import Path

ST_CLOCK = 2002653.0                                    # the Atari ST's PSG clock (8010613 Hz / 4), as psgplay emulates it
AY_CLOCK = 1750000.0                                    # the Next's: 28 MHz / 16
STREAM_BYTES = (2, 2, 2, 1, 1, 1, 1)
WINDOW, LZ_MIN, LZ_LONG = 2047, 2, 17
LZ_MAX = 255
_REG = {'plo_a': 0, 'phi_a': 1, 'plo_b': 2, 'phi_b': 3, 'plo_c': 4, 'phi_c': 5, 'noise': 6, 'iomix': 7, 'level_a': 8, 'level_b': 9, 'level_c': 10,
        'plo_env': 11, 'phi_env': 12, 'shape': 13}


def frms(sndh):
    """The SNDH header's FRMS tag: each subtune's length in frames"""
    i, j = sndh.index(b'FRMS') + 4, sndh.index(b'##') + 2
    return list(struct.unpack_from('>%dI' % int(sndh[j:j + 2]), sndh, i))


def rows_of(text, frames):
    """The text of a psgplay trace -> the registers 0 to 13 behind each of the first `frames` play calls"""
    state, rows, begun = [0] * 14, [], False
    for line in text:
        f = line.split()
        if len(f) < 4:
            continue
        if f[0] == 'wch' and f[-1] == 'play':
            if begun:
                rows.append(bytes(state))
            begun = True
            if len(rows) == frames:
                return rows
        elif f[0] == 'psg' and f[3] == 'wr' and f[-1] in _REG:
            state[_REG[f[-1]]] = int(f[5][:2], 16) if f[4] == 'u16' else int(f[5], 16)
        elif f[0] == 'mfp' and f[3] == 'wr' and f[-1] == 'tacr' and begun and int(f[5], 16):
            raise ValueError('frame %d starts timer A: a sampled drum, which this module has no player for' % len(rows))
    raise ValueError('%d frames traced, %d wanted' % (len(rows), frames))


def trace(psgplay, sndh, subtune, frames, fps=50):
    """One subtune by psgplay (github.com/frno7/psgplay), which emulates the machine"""
    with tempfile.TemporaryDirectory() as d:
        t = Path(d) / 't.txt'
        subprocess.run([str(psgplay), '--trace=psg,mfp,wch,irq', '--length=%d' % (frames // fps + 4), '-t', str(subtune), '--trace-output=%s' % t, str(sndh)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with open(t) as f:
            return rows_of(f, frames)


def ym_to_ay(rows, clock=ST_CLOCK):
    """The YM's rows -> the Next's registers 0 to 10: periods for the Next's clock, mixer and volumes as they are"""
    k, out = AY_CLOCK / clock, []
    scale = lambda p, hi: max(1, min(hi, int(round(p * k)))) if p else 0
    for i, r in enumerate(rows):
        a = bytearray(11)
        for c in range(3):
            p = scale(r[2 * c] | (r[2 * c + 1] & 15) << 8, 4095)
            a[2 * c], a[2 * c + 1], a[8 + c] = p & 0xFF, p >> 8, r[8 + c] & 0x1F
            if a[8 + c] & 0x10:
                raise ValueError('frame %d: channel %s follows the envelope, which this module has no player for' % (i, 'ABC'[c]))
        a[6], a[7] = scale(r[6] & 31, 31), r[7] & 0x3F
        out.append(bytes(a))
    return out


def heard(a):
    """What is to be heard of a frame of registers"""
    k = []
    for c in range(3):
        v, no_tone, no_noise = a[8 + c], a[7] >> c & 1, a[7] >> (c + 3) & 1
        k += [v, no_tone, no_noise, 0 if no_tone else a[2 * c] | a[2 * c + 1] << 8] if v else [0, 0, 0, 0]
    return (*k, a[6] if any(a[8 + c] and not a[7] >> (c + 3) & 1 for c in range(3)) else 0)


def canon(ay):
    """The same to the ear, with less to store: a silent channel keeps its period and mixer bits, a channel without tone its period, the noise its own"""
    out, prev = [], bytes([0] * 7 + [0x3F])
    for a in ay:
        r, mix = bytearray(a), 0
        for c in range(3):
            tone, noise = a[7] >> c & 1, a[7] >> (c + 3) & 1
            if not a[8 + c]:
                tone, noise = prev[7] >> c & 1, prev[7] >> (c + 3) & 1
            if not a[8 + c] or tone:
                r[2 * c], r[2 * c + 1] = prev[2 * c], prev[2 * c + 1]
            mix |= tone << c | noise << (c + 3)
        r[7] = mix
        if all(a[7] >> (c + 3) & 1 or not a[8 + c] for c in range(3)):
            r[6] = prev[6]
        prev = bytes(r[:8])
        out.append(bytes(r))
    return out


def loops(ay, start, period):
    """Does the music go on from frame start + period as from frame start, in all that is here?"""
    h = [heard(a) for a in ay]
    return len(h) >= start + period + min(period, 250) and h[start + period:] == h[start:len(h) - period]


def loop(ay, least=100, tail=250):
    """The earliest way round: (start, period), or None"""
    h, best = [heard(a) for a in ay], None
    n = len(h)
    for p in range(least, n - tail):
        if h[n - tail:] != h[n - tail - p:n - p]:
            continue
        s = next((i + 1 for i in range(n - p - 1, -1, -1) if h[i] != h[i + p]), 0)
        if n - p - s >= tail and (best is None or s + p < sum(best)):
            best = (s, p)
    return best


def streams(ay):
    """A part's seven streams (STREAM_BYTES a frame each). The periods' steps begin at 0: a part stands for itself"""
    out, prev = [bytearray() for _ in STREAM_BYTES], [0, 0, 0]
    for a in ay:
        for c in range(3):
            p = a[2 * c] | a[2 * c + 1] << 8
            out[c] += ((p - prev[c]) & 0xFFFF).to_bytes(2, 'little')
            prev[c] = p
            out[3 + c].append(a[8 + c] | (a[7] >> c & 1) << 5 | (a[7] >> (c + 3) & 1) << 6)
        out[6].append(a[6])
    return [bytes(s) for s in out]


def unstream(parts, n):
    """The inverse: n frames of registers 0 to 10"""
    prev, out = [0, 0, 0], []
    for i in range(n):
        r, mix = bytearray(11), 0
        for c in range(3):
            prev[c] = (prev[c] + (parts[c][2 * i] | parts[c][2 * i + 1] << 8)) & 0xFFFF
            v = parts[3 + c][i]
            r[2 * c], r[2 * c + 1], r[8 + c] = prev[c] & 0xFF, prev[c] >> 8, v & 0x1F
            mix |= (v >> 5 & 1) << c | (v >> 6 & 1) << (c + 3)
        r[6], r[7] = parts[6][i], mix
        out.append(bytes(r))
    return out


def _matches(data, window=WINDOW):
    """For each place the longest match in the window and its distance"""
    import numpy as np
    d = np.frombuffer(data, np.uint8)
    n = len(d)
    best, dist, at = np.zeros(n, np.int32), np.zeros(n, np.int32), np.arange(n, dtype=np.int32)
    for lag in range(1, min(window, n - 1) + 1):
        same = d[lag:] == d[:-lag]
        if not same.any():
            continue
        stop = np.where(same, n, at[lag:])
        run = np.minimum.accumulate(stop[::-1])[::-1] - at[lag:]
        better = run > best[lag:]
        best[lag:][better], dist[lag:][better] = run[better], lag
    return np.minimum(best, LZ_MAX).tolist(), dist.tolist()


def lz_encode(data, window=WINDOW):
    """The shortest tokens for the data"""
    n = len(data)
    best, dist = _matches(data, window)
    cost, lit, how = [0] * (n + 1), [1] * (n + 1), [0] * n          # from a place on: a token begins there; within a run of literals; the token
    lit[n] = 0
    for i in range(n - 1, -1, -1):
        lit[i] = 1 + min(lit[i + 1], cost[i + 1])
        c, h = 1 + lit[i], 0
        for m in {*range(LZ_MIN, min(best[i], 40) + 1), best[i]} if best[i] >= LZ_MIN else ():
            v = (2 if m < LZ_LONG else 3) + cost[i + m]
            if v < c or v == c and m > h:
                c, h = v, m
        cost[i], how[i] = c, h
    out, i = bytearray(), 0
    while i < n:
        if how[i]:
            m, d = how[i], dist[i]
            out.append(0x80 | min(m - LZ_MIN, 15) << 3 | d >> 8)
            if m >= LZ_LONG:
                out.append(m - LZ_LONG)
            out.append(d & 0xFF)
            i += m
        else:
            j = i + 1
            while j < n and j - i < 128 and lit[j] <= cost[j]:
                j += 1
            out += bytes([j - i - 1]) + data[i:j]
            i = j
    return bytes(out)


def lz_decode(enc, count):
    """The player's decoder"""
    out, p = bytearray(), 0
    while len(out) < count:
        t = enc[p]
        p += 1
        if t < 0x80:
            out += enc[p:p + t + 1]
            p += t + 1
            continue
        m = (t >> 3 & 15) + LZ_MIN
        if m == LZ_LONG:
            m += enc[p]
            p += 1
        d = (t & 7) << 8 | enc[p]
        p += 1
        if not 1 <= d <= len(out):
            raise ValueError('a copy from before the start')
        for _ in range(m):
            out.append(out[-d])
    if len(out) != count or p != len(enc):
        raise ValueError('the stream does not end with its part')
    return bytes(out)
