"""Compare a board's floating bus with nexclash/floatbus.py (GPL-3.0-or-later, part of nexclash).

    python tools/hwtests/floatbus_read.py FOLDER       the folder with floatbus.nex's FLOATBUS.TXT and FLOATB1-4.BIN
    python tools/hwtests/floatbus_read.py --selfcheck

Prints the text, then per capture: where the first picture byte came, and every T of two frames against the model once
the two are laid over each other. How far they had to be moved is what the text's T value gives (14336 / 14360 = the model).
"""
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from nexclash import floatbus  # noqa: E402

P, N = 43, 3328                 # floatbus.asm: T between two INs, INs a capture
BASE = 53                       # T of sample 0 at delay 0
FILES = (('1', 'as started', None), ('2', '48K', '48K'), ('3', '128K', '128K'), ('4', '+3, port 0FFD', None))


def picture(o):
    """the test's screen: offset -> byte"""
    x = o & 31
    if o >= 6144:
        return (0x20 if o < 6176 else 0x60) | x
    return x | (0 if o < 32 else 0x80 if 256 <= o < 288 else 0xC0)


def unfold(b):
    """a .BIN (capture after capture) -> the bus, a byte a T"""
    return bytes(b[t % P * N + t // P] for t in range(P * N))


def compare(bus, model):
    """-> (T of the first picture byte, [(T from it, byte, the model's byte)])"""
    idle = collections.Counter(bus).most_common(1)[0][0]
    first = next((t for t in range(2000, len(bus)) if bus[t] != idle), None)
    if first is None or model is None:
        return first, idle, []
    d, frame = floatbus.FIRST[model] - first, floatbus.FRAME[model]
    want = [floatbus.value((t + d) % frame, picture, model) for t in range(len(bus))]
    return first, idle, [(t - first, a, w) for t, (a, w) in enumerate(zip(bus, want)) if a != w]


def report(b, model):
    if len(b) != P * N:
        return '%d bytes, not %d: an unfinished file' % (len(b), P * N)
    bus = unfold(b)
    first, idle, bad = compare(bus, model)
    if first is None:
        return 'no picture byte: always %02X' % idle
    s = 'first picture byte at T %d (up to 3 T early: the start on the HALT grid), idle byte %02X\n    from there: %s' % (
        first + BASE, idle, bus[first:first + 24].hex(' ').upper())
    if model:
        s += '\n    %d of %d T differ from the model' % (len(bad), len(bus))
        if bad:
            s += ': ' + ', '.join('+%d %02X not %02X' % x for x in bad[:6])
    return s


def selfcheck():
    """the model's own bus, folded as the board stores it, reads back with no difference; one byte changed is found"""
    bad = []
    for model in floatbus.FIRST:
        bus = bytearray(floatbus.value((t + BASE) % floatbus.FRAME[model], picture, model) for t in range(P * N))
        for hit in (0, 1):
            if hit:
                bus[floatbus.FIRST[model]] ^= 1
            b = bytes(bus[k + P * i] for k in range(P) for i in range(N))
            first, idle, diff = compare(unfold(b), model)
            if (first, idle, len(diff)) != (floatbus.FIRST[model] - BASE, 0xFF, hit):
                bad.append('floatbus_read: %s %s' % (model, (first, idle, len(diff), hit)))
    return bad


def main(argv):
    if argv == ['--selfcheck']:
        bad = selfcheck()
        print('\n'.join(bad) or 'floatbus_read: OK')
        return bool(bad)
    if len(argv) != 1:
        print(__doc__)
        return 2
    txt = os.path.join(argv[0], 'FLOATBUS.TXT')
    if os.path.exists(txt):
        print(open(txt, encoding='ascii', errors='replace').read())
    for n, name, model in FILES:
        p = os.path.join(argv[0], 'FLOATB%s.BIN' % n)
        print('%s: %s' % (name, report(open(p, 'rb').read(), model) if os.path.exists(p) else 'no file'))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
