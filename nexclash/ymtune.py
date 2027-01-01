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


def _made_up(seed, n):
    """n frames of a tune of nobody's: notes, slides, arpeggios and noise. Its bars come again after some 700 frames, so that the periods' streams hold copies
    from more than 1K back, and two of three kinds of bars change as they come again: literals, short and long copies"""
    import random
    r = random.Random(seed)
    bars = [[(r.choice((0, 0, 1, -3)), r.randrange(40, 2000), r.randrange(4), r.randrange(32), r.randrange(4)) for _ in range(3)] for _ in range(14)]
    longs, out, at = [r.choice((7, 24, 48, 130)) for _ in bars], [], 0
    longs[0] += 700 - sum(longs) if sum(longs) < 700 else 0
    while len(out) < n:
        bar, long, at = bars[at % len(bars)], longs[at % len(bars)], at + 1
        for k in range(long):
            a, mix = bytearray(11), 0
            for c, (slide, period, kind, noise, how) in enumerate(bar):
                p = (period + slide * k + (kind == 1) * 90 * (k % 3) + (kind == 2) * r.randrange(3)) & 0xFFF
                a[2 * c], a[2 * c + 1], a[8 + c] = p & 255, p >> 8, max(0, 15 - k // (2 + how))
                mix |= (kind == 3) << c | (kind != 3) << (c + 3)
                a[6] = noise if kind == 3 else a[6]
            a[7] = mix
            out.append(bytes(a))
    return out[:n]


def play(frames, defines=(), then=40, spoil=None):
    """ymplay.asm in a simulator: a tune of two parts (the second one comes again and again) for its length and THEN frames more -> (frames that
    differ from what was packed, the longest frame and the sum of all in T states, frames). spoil(memory, symbols): a planted fault"""
    import os
    from . import hooklib
    from .sk import rw_simulator
    code, syms = hooklib.assemble(os.path.join(hooklib.LIB, 'ymplay_selftest.asm'), defines)
    window = 1023 if 'YP_1K' in defines else WINDOW
    half, org, far, round_ = len(frames) // 5, 0x0100, 0, 0
    parts, m = (frames[:half], frames[half:]), [0] * 65536
    m[org:org + len(code)] = code
    rec = syms['YP_TUNES'] + 2
    m[rec - 2], m[rec - 1], m[rec] = rec & 255, rec >> 8, 1
    at, put = rec + 1, 0x8000          # (the streams where a page would be too small for them)
    for p in parts:
        m[at:at + 2], at = len(p).to_bytes(2, 'little'), at + 2
        for s in streams(p):
            e = lz_encode(s, window)
            far += window > 1023 and e != lz_encode(s, 1023)    # a copy from the ring's far half
            round_ += len(s) > 2 * window                       # the ring filled more than twice
            m[at:at + 3], at = [0x30, put & 255, put >> 8], at + 3
            m[put:put + len(e)], put = e, put + len(e)
    if put > 0xF000 or at > 0x2000:
        raise ValueError('the made-up tune is too long for the test')
    if spoil:
        spoil(m, syms)
    sim, end = rw_simulator()(m, {'SP': 0xFF00}), 0xFFF0
    hooklib.NextModel(sim, 3)
    rg, mem, ops = sim.registers, sim.memory, sim.opcodes

    def call(name, a=0):
        rg[0], rg[hooklib.SP], rg[hooklib.PC] = a, 0xFEFE, syms[name]
        mem[0xFEFE], mem[0xFEFF] = end & 255, end >> 8
        t = rg[hooklib.T]
        while rg[hooklib.PC] != end:
            ops[mem[rg[hooklib.PC]]]()
            if rg[hooklib.T] - t > 200000:
                raise ValueError('%s does not come back' % name)
        return rg[hooklib.T] - t

    call('yp_start', 1)
    wrong, most, total, loop_ = 0, 0, 0, frames[half:]
    for k in range(len(frames) + then):
        t = call('yp_frame')
        want = frames[k] if k < len(frames) else loop_[(k - len(frames)) % len(loop_)]
        wrong += bytes(mem[syms['yp_regs']:syms['yp_regs'] + 11]) != want
        most, total = max(most, t), total + t
    if not round_ or window > 1023 and not far:
        raise ValueError('the made-up tune does not try the whole ring')
    return wrong, most, total, len(frames) + then


def selfcheck():
    """[(what, problems)] for selftest.py --tools"""
    out, t = [], {}
    for name, d in (('2K rings', ()), ('1K rings', ('YP_1K',))):
        for fast in ((), ('YP_FAST',)):
            runs = [play(_made_up(seed, 3200), d + fast) for seed in (1, 2, 3)]
            t[name, bool(fast)] = [sum(r[2] for r in runs) / sum(r[3] for r in runs), max(r[1] for r in runs)]
            out.append(('ymplay, %s%s: 3 made-up tunes, %d frames: every register as it was packed; %d T a frame, the longest %d'
                        % (name, ', YP_FAST' if fast else '', sum(r[3] for r in runs), *t[name, bool(fast)]),
                        ['%d frames differ' % sum(r[0] for r in runs)] if any(r[0] for r in runs) else []))
        slow, quick = t[name, False][0], t[name, True][0]
        out.append(('ymplay, %s: YP_FAST takes %.0f %% of the time' % (name, 100 * quick / slow), [] if quick < .6 * slow else ['not faster']))

    def page_round(m, syms):                                # the ring's next page: one too far
        a = syms['yp_round_d']
        m[a] = 0                                            # INC D
    bad = play(_made_up(1, 3200), ('YP_FAST',), spoil=page_round)[0]
    out.append(('ymplay negative: a copy that does not go on into the ring\'s next page is caught (%d frames)' % bad, [] if bad else ['not seen']))
    return out
