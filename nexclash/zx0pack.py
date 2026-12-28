"""ZX0 (version 2, standard) packing in plain Python, for data a build carries in its own pages (hooks: asm/lib/dzx0.inc).
No outside program. Its streams are not those of the pinned zx0 (nexclash/nxc.py zx0()), which stays what makes a .nxc:
it is greedy with one step of looking ahead, so the result is somewhat larger. nxc.unzx0() reads both.

    from nexclash import zx0pack
    packed = zx0pack.pack(data)

`python -m nexclash.zx0pack` = selfcheck(); with files: the packed sizes beside the pinned zx0's, where one is there.
"""
import sys

MAX_OFFSET = 32640          # the offset's high part is an Elias gamma number up to 255; 256 is the end's mark
MAX_RUN = 0xFFFF
ENOUGH = 256                # a copy this long ends the looking
TRIES = 24                  # places looked at for one match, the nearest first


def _bits(v):
    return 2 * v.bit_length() - 1           # an interlaced Elias gamma number


def pack(data):
    """-> the ZX0 stream of data (1 byte or more)"""
    data = bytes(data)
    n = len(data)
    if not n:
        raise ValueError('zx0pack: nothing to pack')
    out, bit, seen = bytearray(), [0, 0], {}

    def put(b):
        if not bit[1]:
            bit[0], bit[1] = len(out), 128
            out.append(0)
        if b:
            out[bit[0]] |= bit[1]
        bit[1] >>= 1

    def elias(v, flip=0, lead=None):
        """lead: the index of a byte that takes the first bit in its bit 0 (a new offset's low byte)"""
        k = v.bit_length() - 1
        stream = []
        for i in range(k - 1, -1, -1):
            stream += [0, (v >> i & 1) ^ flip]
        stream.append(1)
        for j, b in enumerate(stream):
            if not j and lead is not None:
                out[lead] |= b
            else:
                put(b)

    def length(at, offset):
        """how many bytes from at repeat those `offset` before them: in growing slices, then the odd ones"""
        k, step, most, back = 0, 8, min(n - at, MAX_RUN), at - offset
        while k < most:
            s = min(step, most - k)
            if data[at + k:at + k + s] == data[back + k:back + k + s]:
                k += s
                step *= 2
            elif s == 1:
                break
            else:
                step = s >> 1
        return k

    def best(i, behind_literals, last):
        """-> (bits saved, length, offset) of the best copy at i; (0, 1, 0): a literal"""
        got = (0, 1, 0)
        if behind_literals and i >= last:
            k = length(i, last)
            if k:
                got = max(got, (8 * k - 1 - _bits(k), k, last))
        for p in reversed(seen.get(data[i:i + 2], ())[-TRIES:]):
            offset = i - p
            if offset > MAX_OFFSET or got[1] >= ENOUGH:
                break
            if got[1] > 2 and (i + got[1] > n or i + got[1] <= n and data[i + got[1] - 1:i + got[1]] != data[p + got[1] - 1:p + got[1]]):
                continue                                    # a farther place must copy more to save more
            k = length(i, offset)
            if k > 1:
                g = 8 * k - 8 - _bits((offset - 1) // 128 + 1) - _bits(k - 1)
                if g > got[0]:
                    got = (g, k, offset)
        return got

    def remember(a, b):
        for q in range(a, b):
            seen.setdefault(data[q:q + 2], []).append(q)

    def literals(a, b, opening):
        if not opening:
            put(0)
        elias(b - a)
        out.extend(data[a:b])

    i, start, last, opening = 0, 0, 1, True
    while i < n:
        g, k, offset = best(i, i > start, last) if i else (0, 1, 0)
        if 0 < g and k < 32 and i + 1 < n:                             # a better copy one byte on: this byte is a literal
            remember(i, i + 1)
            if best(i + 1, True, last)[0] > g + 8:
                i += 1
                continue
            seen[data[i:i + 2]].pop()
        if g <= 0 or i - start >= MAX_RUN:
            if i - start >= MAX_RUN:
                raise ValueError('zx0pack: more than %d bytes without a repeat: pack it in blocks' % MAX_RUN)
            remember(i, i + 1)
            i += 1
            continue
        behind = i > start
        if behind:
            literals(start, i, opening)
            opening = False
        if behind and offset == last:
            put(0)
            elias(k)
        else:
            put(1)
            elias((offset - 1) // 128 + 1, 1)
            out.append((127 - (offset - 1) % 128) << 1)
            elias(k - 1, lead=len(out) - 1)
            last = offset
        remember(i, i + k)
        i += k
        start = i
    if start < n:
        literals(start, n, opening)
    put(1)
    elias(256, 1)                                           # the end's mark
    return bytes(out)


def selfcheck():
    """-> failures: every made-up block comes back from nxc.unzx0 (the loader's own checks), repeats shrink, and a damaged stream does not"""
    import random
    from . import nxc
    r = random.Random(5)
    noise = bytes(r.randrange(256) for _ in range(3000))
    words = [bytes(r.randrange(4) for _ in range(r.randrange(2, 12))) for _ in range(30)]
    cases = {'one byte': b'\x07', 'two the same': b'\x00\x00', 'zeros': bytes(16384), 'noise': noise, 'words': b''.join(r.choice(words) for _ in range(900))[:8192],
             'far repeat': noise[:200] + bytes(MAX_OFFSET - 200) + noise[:200], 'too far': noise[:200] + bytes(MAX_OFFSET) + noise[:200],
             'alternating': b'ab' * 500 + b'x' + b'ab' * 500}
    bad = []
    for what, data in cases.items():
        z = pack(data)
        try:
            back = nxc.unzx0(z, len(data))
        except Exception as e:                              # noqa: BLE001 - any failure of the reader is this packer's
            back = str(e)
        if back != data:
            bad.append('zx0pack: %s does not come back (%s)' % (what, str(back)[:60]))
    if len(pack(bytes(16384))) > 10 or len(pack(cases['words'])) > 8192 // 2:
        bad.append('zx0pack: repeats are not packed')
    z = bytearray(pack(cases['words']))
    z[len(z) // 2] ^= 0x10
    try:
        if nxc.unzx0(bytes(z), 8192) == cases['words']:
            bad.append('zx0pack: the check cannot tell a damaged stream')
    except Exception:                                       # noqa: BLE001 - refused, as it should be
        pass
    return bad


def main(argv):
    import time
    from . import nxc, nxcout
    if not argv:
        bad = selfcheck()
        print('zx0pack selfcheck: %s' % ('PASS' if not bad else 'FAIL ' + '; '.join(bad)))
        return 1 if bad else 0
    try:
        nxc.ZX0_DIR = nxcout.zx0_dir()
    except RuntimeError as e:
        nxc.ZX0_DIR = ''
        print('no pinned zx0: %s' % e)
    for path in argv:
        with open(path, 'rb') as f:
            data = f.read()
        total, other, t0 = 0, 0, time.time()
        for a in range(0, len(data), 16384):
            block = data[a:a + 16384]
            z = pack(block)
            assert nxc.unzx0(z, len(block)) == block
            total += len(z)
            other += len(nxc.zx0(block)) if nxc.ZX0_DIR else 0
        print('%s: %d bytes, packed %d (%.0f %%), pinned zx0 %s, %.1f s' % (path, len(data), total, 100 * total / max(1, len(data)), other or '-', time.time() - t0))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
