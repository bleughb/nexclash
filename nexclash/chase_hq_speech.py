"""Chase H.Q. (Ocean, 1989; 128K), "Arcade speech": sound files -> the pages that asm/chase_hq_speech.asm plays from.

    python -m nexclash.chase_hq_speech steps        writes asm/chase_hq_speech_steps.asm, the two tables

A sample is 4 bits, a sign and 3 bits: the difference to the last one, as so many eighths of the step; the step goes up after a big one and down after
a small one. 18.6 kHz, two samples a byte, the high half first, 8 bits when they are put together again. The sound files are nobody's to pass on: they
come from the folder NEXCLASH_SPEECH, which is never in this repository; without it the line of the menu does nothing."""
import math
import os
import struct
import sys
import wave

PAGE = 8192
FIRST, LAST = 172, 219                                  # pages, PG_SAY in asm/chase_hq_shared.asm
RATE = 28000000 / 32 / 47                               # samples a second, as the DMA sends them
STEPS = (1, 1.5, 2.2, 3.2, 4.5, 6.3, 8.8, 12, 16, 21, 28, 37, 49, 64, 84, 110)
NEXT = (-1, -1, -1, 0, 1, 2, 3, 4)
LOUD = 122                                              # the loudest sample of each phrase, of 127
PRESS = 1.8                                             # the quiet parts come up by 5 dB, the loudest stay
BEAM = 24
# the phrases in the order of the Y_ numbers in asm/chase_hq_speech.asm: the sound file, and how many seconds of it, 0: all
PHRASES = (('0000', 0),
           ('0451', 0), ('0174', 0), ('0251', 0), ('035d', 0), ('0451', 0),
           ('0460', 0), ('0497', 0), ('04b7', 0), ('0460', 0), ('0497', 0),
           ('08dd', 0), ('0a80', 0), ('0460', 0), ('094e', 0), ('09f2', 0), ('0a4c', 0),
           ('067e', 0), ('075f', 0), ('09a5', 0), ('0bc0', 0.747), ('0afc', 0), ('0bc0', 0), ('0d14', 0),
           ('0ad1', 0), ('0840', 0), ('0ab2', 0), ('085d', 0), ('06d2', 0))


def tables():
    """-> (differences, the step that follows), 16 x 16 each: step, then the 4 bits"""
    d, n = [], []
    for i, s in enumerate(STEPS):
        for k in range(16):
            v = int(s * (2 * (k & 7) + 1) / 8 + .5)
            d.append(-v if k & 8 else v)
            n.append(max(0, min(len(STEPS) - 1, i + NEXT[k & 7])))
    return d, n


def steps_asm():
    d, n = tables()
    row = lambda t, f: ''.join('        db %s\n' % ','.join(str(f(v)) for v in t[i:i + 16]) for i in range(0, 256, 16))
    return '; made by nexclash/chase_hq_speech.py: do not change by hand\n' + row(d, lambda v: v & 255) + row(n, lambda v: v * 16)


def decode(data):
    d, n = tables()
    b, s, out = 128, 0, []
    for x in data:
        for v in (x >> 4, x & 15):
            b, s = (b + d[s * 16 + v]) & 255, n[s * 16 + v]
            out.append(b)
    return out


def encode(want):
    """samples 0 to 255 -> bytes: of all the ways to go on, the BEAM best ones are followed"""
    d, n = tables()
    ways = {(128, 0): (0, None)}
    trail = []
    for w in want:
        new = {}
        for (b, s), (e, _) in ways.items():
            for v in range(16):
                c = b + d[s * 16 + v]
                if 0 <= c <= 255:
                    k, t = (c, n[s * 16 + v]), e + (c - w) * (c - w)
                    if k not in new or t < new[k][0]:
                        new[k] = (t, ((b, s), v))
        ways = dict(sorted(new.items(), key=lambda x: x[1][0])[:BEAM])
        trail.append({k: x[1] for k, x in ways.items()})
    k = min(ways, key=lambda k: ways[k][0])
    out = []
    for t in reversed(trail):
        k, v = t[k]
        out.append(v)
    out.reverse()
    return bytes(a << 4 | b for a, b in zip(out[::2], out[1::2]))


def samples(path, seconds=0):
    """a sound file, or its beginning -> 0 to 255 around 128, as loud as they can be, from silence to silence"""
    with wave.open(path) as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise ValueError('%s: 16 bits, one channel' % path)
        r = w.getframerate()
        n = int(seconds * r) or w.getnframes()
        x = struct.unpack('<%dh' % n, w.readframes(n))
    m = sum(x) / len(x)
    x = [v - m for v in x]
    top = max(map(abs, x))
    first = next(i for i, v in enumerate(x) if abs(v) > top / 60)
    last = len(x) - next(i for i, v in enumerate(reversed(x)) if abs(v) > top / 60)
    x = x[max(0, first - r // 100):last + r // 50]
    n = int(len(x) * RATE / r)
    out = []
    for i in range(n):                                  # to the DMA's rate
        p = i * r / RATE
        j = int(p)
        out.append(x[j] + (x[min(j + 1, len(x) - 1)] - x[j]) * (p - j))
    out = [math.tanh(PRESS * v / top) / math.tanh(PRESS) for v in out]
    ramp = 100
    out = [v * min(1, i / ramp, (n - 1 - i) / ramp) * LOUD for i, v in enumerate(out)] + [0] * 32
    return [128 + int(round(v)) for v in out + [0] * (len(out) % 2)]


def folder():
    return os.environ.get('NEXCLASH_SPEECH') or None


def pages(path=None):
    """-> {page: bytes}: at the beginning 8 bytes a phrase: page, place at slot 6, how many bytes"""
    path = path or folder()
    data, table, made = bytearray(8 * len(PHRASES)), [], {}
    for p in PHRASES:
        if p not in made:
            b = encode(samples(os.path.join(path, p[0] + '.wav'), p[1]))
            made[p] = (len(data), len(b))
            data += b
        table.append(made[p])
    for i, (at, n) in enumerate(table):
        data[8 * i:8 * i + 5] = struct.pack('<BHH', FIRST + at // PAGE, 0xC000 + at % PAGE, n)
    if len(data) > (LAST + 1 - FIRST) * PAGE:
        raise ValueError('the phrases take %d pages' % (len(data) // PAGE + 1))
    return {FIRST + i // PAGE: bytes(data[i:i + PAGE]).ljust(PAGE, b'\0') for i in range(0, len(data), PAGE)}


if __name__ == '__main__':
    if sys.argv[1:] == ['steps']:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'asm', 'chase_hq_speech_steps.asm'), 'w', encoding='utf-8') as f:
            f.write(steps_asm())
