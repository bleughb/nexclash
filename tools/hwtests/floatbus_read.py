"""Compare a board's floating bus with nexclash/floatbus.py (GPL-3.0-or-later, part of nexclash).

    python tools/hwtests/floatbus_read.py FOLDER       the folder with floatbus.nex's FLOATBUS.TXT and FLOATB1-6.BIN
    python tools/hwtests/floatbus_read.py --selfcheck

Prints the text, then per capture: where the first picture byte came, and every T of two frames against the model once
the two are laid over each other. How far they had to be moved is what the text's T value gives (14336 / 14360 = the model).
A run at 60 Hz (the first picture byte below T 12000) is laid over a frame of LINES60 lines.
FLOATB5 / 6: how long the ULA made an access wait, by the T it started at, against the published pattern (6,5,4,3,2,1,0,0 T in each 8
of the picture's 128 T a line). The boards measured (README.md) have the first wait 3 T before the first picture byte, and so has the Next's model (floatbus.NEXT_WAITS).
"""
import collections
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from nexclash import floatbus  # noqa: E402

P, N = 43, 3328                 # floatbus.asm: T between two INs, INs a capture
BASE = 53                       # T of sample 0 at delay 0
FILES = (('1', 'as started', None), ('2', '48K', '48K'), ('3', '128K', '128K'), ('4', '+3, port 0FFD', None))

# floatbus.asm waits_t: name, steps, from the last line but one, T of the instruction, its bus cycles (waits, T), pages 16K it reads
LD = ((0, 4), (1, 3))
KINDS = (('LD A,(HL) bank 5, line 0', 272, 0, LD, 5), ('LD A,(HL) bank 5, last 2 lines', 272, 1, LD, 5), ('LD (HL),A bank 5', 36, 0, LD, 5),
         ('INC (HL) bank 5', 36, 0, ((0, 4), (1, 3), (1, 1), (1, 3)), 5), ('IN A,(C) BFFE', 36, 0, ((0, 9), (1, 3)), 5),
         ('OUT (C),A BFFE', 36, 0, ((0, 9), (1, 3)), 5), ('IN A,(C) 40FF', 36, 0, ((0, 8), (1, 1), (1, 1), (1, 1), (1, 1)), 5),
         ('IN A,(C) 40FE', 36, 0, ((0, 8), (1, 1), (1, 3)), 5),
         ('code in bank 5', 36, 0, ((1, 4), (1, 4), (1, 4), (1, 3), (1, 3)), 5)) + tuple(
             ('LD A,(HL) bank %d at D000' % b, 36, 0, LD, b) for b in (5, 7, 1, 4, 0)) + (('bank 5, switched off', 36, 0, LD, None),)
SLOW = {'48K': (5,), '128K': (1, 3, 5, 7)}
LINES60 = 264                   # lines a frame at 60 Hz, in 48K and 128K timing alike
AFTER = 41                      # T from the end of the access to the first sample; then 25 T each


def picture(o):
    """the test's screen: offset -> byte"""
    x = o & 31
    if o >= 6144:
        return (0x20 if o < 6176 else 0x60) | x
    return x | (0 if o < 32 else 0x80 if 256 <= o < 288 else 0xC0)


def unfold(b):
    """a .BIN (capture after capture) -> the bus, a byte a T"""
    return bytes(b[t % P * N + t // P] for t in range(P * N))


def compare(bus, model, frame=None):
    """frame: T a frame, None: the model's -> (T of the first picture byte, the idle byte, [(T from it, byte, the model's byte)])"""
    idle = collections.Counter(bus).most_common(1)[0][0]
    first = next((t for t in range(2000, len(bus)) if bus[t] != idle), None)
    if first is None or model is None:
        return first, idle, []
    d, frame = floatbus.FIRST[model] - first, frame or floatbus.FRAME[model]
    want = [floatbus.value((t + d) % frame, picture, model) for t in range(len(bus))]
    return first, idle, [(t - first, a, w) for t, (a, w) in enumerate(zip(bus, want)) if a != w]


def wait(t, first, model):
    """T a cycle that starts t after the interrupt waits, with the first wait at `first`"""
    y, c = divmod(t - first, floatbus.LINE[model])
    return (6, 5, 4, 3, 2, 1, 0, 0)[c & 7] if 0 <= y < 192 and c < 128 else 0


def expected(t, cycles, first, model):
    t0 = t
    for slow, n in cycles:
        t += (wait(t, first, model) if slow else 0) + n
    return t - t0 - sum(n for _, n in cycles)


def records(top, model):
    """(kind, T the access starts at, its cycles, whether it should wait) for every record; top: T of the first picture byte"""
    for i, (_, steps, last, cycles, bank) in enumerate(KINDS):
        a = top - 16 + (8 + 190 * floatbus.LINE[model] if last else 0)
        for k in range(steps):
            yield i, a + k, cycles, bank in SLOW[model]


def decode(rec, t, cycles, bus):
    """the waits (0-40) that make the record's 15 bytes the bus's (bus: T -> byte) -> a list, one number when it is clear"""
    end = t + sum(n for _, n in cycles) + AFTER
    return [w for w in range(41) if all(bus(end + w + 25 * i) == v for i, v in enumerate(rec[1:16]))]


def waits(b, top, model, seen=None):
    """seen: the same machine's own bus (unfold()), None: the model's -> text: where the waits start against the bus, and every record that is not the pattern"""
    if seen is None:
        def bus(t):
            return floatbus.value(t - top + floatbus.FIRST[model], picture, model)
    else:
        late = compare(seen, None)[0] - top

        def bus(t):
            return seen[t + late]
    rows = [(i, t, cy, slow, decode(b[16 * n:16 * n + 16], t, cy, bus)) for n, (i, t, cy, slow) in enumerate(records(top, model))]
    odd = [(KINDS[i][0], t, w) for i, t, _, _, w in rows if len(w) != 1]
    rows = [(i, t, cy, slow, w[0]) for i, t, cy, slow, w in rows if len(w) == 1]

    def off(first):
        return [(i, t, w, e) for i, t, cy, slow, w in rows for e in (expected(t, cy, first, model) if slow else 0,) if e != w]
    best = min(range(top - 12, top + 13), key=lambda f: len(off(f)))
    bad = off(best)
    s = 'waits: %d accesses read, %d unclear; best fit: the first wait at T %d, %+d from the first picture byte (the boards: -3); %d differ' % (
        len(rows), len(odd), best, best - top, len(bad))
    for i, (name, *_) in enumerate(KINDS):
        mine, wrong = [r for r in rows if r[0] == i], [x for x in bad if x[0] == i]
        s += '\n    %-30s %3d read, %3d differ; from first byte -8: %s' % (
            name, len(mine), len(wrong), ' '.join(str(r[4]) for r in mine[8:28]))
        if wrong:
            s += '\n        ' + ', '.join('T%+d waits %d not %d' % (t - top, w, e) for _, t, w, e in wrong[:6])
    return s + ''.join('\n    unclear: %s T%+d %s' % (n, t - top, w) for n, t, w in odd[:6])


def frame_of(first, model):
    """T a frame, from the T of the first picture byte: at 60 Hz it comes 23 or 24 lines sooner (NextReg 5 can still read as the old rate)"""
    return LINES60 * floatbus.LINE[model] if model and first is not None and first < 12000 else None


def report(b, model):
    if len(b) != P * N:
        return '%d bytes, not %d: an unfinished file' % (len(b), P * N)
    bus = unfold(b)
    first, idle, bad = compare(bus, model, frame_of(compare(bus, None)[0], model))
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
    for model in SLOW:                      # a 60 Hz run: nothing differs with its own frame, much with the 50 Hz one
        frame, up = frame_of(8963, model), (floatbus.FRAME[model] // floatbus.LINE[model] - LINES60) // 2 * floatbus.LINE[model]
        bus = bytes(floatbus.value((t + BASE) % frame + up, picture, model) for t in range(P * N))
        if frame_of(floatbus.FIRST[model], model) or compare(bus, model, frame)[2] or not compare(bus, model)[2]:
            bad.append('floatbus_read: %s at 60 Hz' % model)
    for model in SLOW:                      # a board whose waits start at the bus's first byte + shift: the shift is found, nothing differs
        top = floatbus.FIRST[model] + 3
        for shift in (-1, 2):
            b = b''
            for _, t, cy, slow in records(top, model):
                end = t + sum(n for _, n in cy) + AFTER + (expected(t, cy, top + shift, model) if slow else 0) - 3
                b += bytes([0] + [floatbus.value(end + 25 * i, picture, model) for i in range(15)])
            got = waits(b, top, model).split('\n')[0]
            if int(re.search(r'(\d+) unclear', got)[1]) > 45 or ' %+d from' % shift not in got or not got.endswith('; 0 differ'):
                bad.append('floatbus_read: %s %+d: %s' % (model, shift, got))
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
    text = open(txt, encoding='ascii', errors='replace').read() if os.path.exists(txt) else ''
    print(text)
    for n, name, model in FILES:
        p = os.path.join(argv[0], 'FLOATB%s.BIN' % n)
        print('%s: %s' % (name, report(open(p, 'rb').read(), model) if os.path.exists(p) else 'no file'))
    for n, name, model in (('5', '48K ', '48K'), ('6', '128 ', '128K')):
        full = os.path.join(argv[0], 'FLOATB%d.BIN' % (int(n) - 3))
        p, top = os.path.join(argv[0], 'FLOATB%s.BIN' % n), re.search(name + r'FFFF T(\d+)', text)
        if os.path.exists(p) and os.path.exists(full) and top:
            print('%s %s' % (model, waits(open(p, 'rb').read(), int(top[1]), model, unfold(open(full, 'rb').read()))))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
