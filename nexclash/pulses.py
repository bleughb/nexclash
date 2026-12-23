"""Tapes SkoolKit cannot play as they are, rewritten into ones it can: `normal(data)` -> (kind, tape bytes, notes). Standard library only.

- .csw              the recorded edge lengths (versions 1 and 2, RLE and Z-RLE). Where every signal on it decodes as standard ROM blocks with
                    right checksums it becomes a .tap of those blocks; else a .pzx of the edges as they were recorded, nothing guessed.
- .tzx 0x19         generalised data (Speedlock and other timings, written by some tape tools): its pilot becomes pulse blocks; its data a
                    pure data block when a bit is two equal pulses, else pulses.
- .tzx 0x18         a CSW recording inside a TZX: pulses.
- .tap .pzx, other .tzx blocks   unchanged (SkoolKit 10.2 plays them; the C64 blocks 0x16 / 0x17 it does not, and nothing here does).
A block that is damaged is left as it is with a note, so that the loader stops there and says so. The rewritten tape is for playing only:
it is never written out. Lengths are T-states at 3.5 MHz."""
import struct

from . import formats as F

CPU = 3500000
MAX_PULSES = 8 << 20            # about 40 minutes of tape noise
GAP = CPU // 5                  # a pulse this long (0.2 s) ends a signal
# standard ROM timings: pilot, the shortest pilot run taken for one, and the limits of a bit's two pulses together
PILOT, PILOT_MIN, BIT_LO, BIT_MID, BIT_HI = 2168, 200, 900, 2565, 4800
TZX_HEAD = {**{k: (h, a, s, 1) for k, (h, a, s) in {0x10: (4, 2, 2), 0x11: (18, 15, 3), 0x14: (10, 7, 3)}.items()},
            0x12: (4, None, 0, 0), 0x13: (1, 0, 1, 2), 0x15: (8, 5, 3, 1), 0x16: (4, 0, 4, 1), 0x17: (4, 0, 4, 1), 0x18: (4, 0, 4, 1),
            0x19: (4, 0, 4, 1), 0x20: (2, None, 0, 0), 0x21: (1, 0, 1, 1), 0x22: (0, None, 0, 0), 0x23: (2, None, 0, 0), 0x24: (2, None, 0, 0),
            0x25: (0, None, 0, 0), 0x26: (2, 0, 2, 2), 0x27: (0, None, 0, 0), 0x28: (2, 0, 2, 1), 0x2A: (4, 0, 4, 1), 0x2B: (4, 0, 4, 1),
            0x30: (1, 0, 1, 1), 0x31: (2, 1, 1, 1), 0x32: (2, 0, 2, 1), 0x33: (1, 0, 1, 3), 0x34: (8, None, 0, 0), 0x35: (20, 16, 4, 1),
            0x40: (4, 1, 3, 1), 0x5A: (9, None, 0, 0)}


# ------------------------------------------------------------------------------------------- edges

def rle(d, count=None):
    """CSW run lengths -> [samples] (a zero byte: the next four bytes are the length)."""
    out, i, n = [], 0, len(d)
    while i < n:
        v = d[i]
        i += 1
        if not v:
            if i + 4 > n:
                raise F.FormatError('CSW: cut short in a long pulse')
            v = struct.unpack_from('<I', d, i)[0]
            i += 4
        out.append(v)
        if len(out) > MAX_PULSES:
            raise F.FormatError('CSW: more than %d pulses' % MAX_PULSES)
    if count is not None and len(out) != count:
        raise F.FormatError('CSW: %d pulses in it, its header says %d' % (len(out), count))
    return out


def scale(samples, rate):
    """Sample counts -> T-states, rounded so that no error adds up along the tape."""
    if not 4000 <= rate <= 400000:
        raise F.FormatError('CSW: a sampling rate of %d Hz' % rate)
    out, at, t = [], 0, 0
    for s in samples:
        at += s
        e = (at * CPU * 2 + rate) // (2 * rate)
        out.append(e - t)
        t = e
    return out


def csw_pulses(d):
    """A .csw -> ([T-states], the level of the first pulse)."""
    if len(d) < 32:
        raise F.FormatError('.csw: shorter than its header')
    major = d[0x17]
    if major == 1:
        rate, comp, flags, body, count = F._w(d, 0x19), d[0x1B], d[0x1C], d[0x20:], None
    elif major == 2 and len(d) >= 0x34:
        rate, count = struct.unpack_from('<II', d, 0x19)
        comp, flags, body = d[0x21], d[0x22], d[0x34 + d[0x23]:]
    else:
        raise F.FormatError('.csw: version %d is not known' % major)
    if comp == 2:
        body = F.inflate(body, MAX_PULSES, '.csw')
    elif comp != 1:
        raise F.FormatError('.csw: compression type %d is not known' % comp)
    return scale(rle(body, count), rate), flags & 1


def rom_blocks(p):
    """Edges -> ([block bytes], every signal decoded?): the blocks saved with the ROM's timings, right checksum or not."""
    out, i, last, n, clean = [], 0, 0, len(p), True
    while i < n:
        j = i
        while j < n and abs(p[j] - PILOT) < PILOT * 0.2:
            j += 1
        if j - i < PILOT_MIN or j + 2 >= n:
            if p[i] < GAP and j - i > 8:
                clean = False                           # a tone too short for a pilot
            step = max(j - i, 1)
            if step == 1 and p[i] < 1500:
                clean = clean and (not out or i - last < 40)     # noise after a block is harmless, a signal is not
            i += step
            continue
        j += 2                                          # the two sync pulses
        bits, k = [], j
        while k + 1 < n and BIT_LO < p[k] + p[k + 1] < BIT_HI and max(p[k], p[k + 1]) < 2600:
            bits.append(p[k] + p[k + 1] > BIT_MID)
            k += 2
        data = bytes(sum(bits[b + x] << (7 - x) for x in range(8)) for b in range(0, len(bits) - 7, 8))
        if len(data) < 2 or len(bits) % 8 or F._xor(data):
            clean = False
        out.append(data)
        i = last = k
    return out, clean and bool(out)


def pzx(p, level=0):
    """Edges -> a .pzx, one pulse block per signal (the gap that ends it included)."""
    def puls(run, high):
        b = bytearray(b'\0\0' if high else b'')
        i = 0
        while i < len(run):
            j = i
            while j < len(run) and run[j] == run[i] and j - i < 0x7FFF:
                j += 1
            v, c = run[i], j - i
            if c > 1 or v >= 0x8000:
                b += struct.pack('<H', 0x8000 | c)
            b += struct.pack('<HH', 0x8000 | v >> 16, v & 0xFFFF) if v >= 0x8000 else struct.pack('<H', v)
            i = j
        return b'PULS' + struct.pack('<I', len(b)) + bytes(b)
    out, run = bytearray(b'PZXT\x02\0\0\0\x01\0'), []
    for i, v in enumerate(p):
        run.append(min(v, 0x7FFFFFFF))
        if v >= GAP or i == len(p) - 1:
            out += puls(run, (level + i + 1 - len(run)) & 1)
            run = []
    return bytes(out)


# ------------------------------------------------------------------------------------------- .tzx blocks

def _symbols(d, i, count, npulses):
    """A symbol table -> [(flags, (pulses up to the first zero))], next offset."""
    out = []
    for _ in range(count):
        if i + 1 + 2 * npulses > len(d):
            raise F.FormatError('generalised data: its symbol table is cut short')
        ps = struct.unpack_from('<%dH' % npulses, d, i + 1)
        out.append((d[i] & 3, ps[:ps.index(0)] if 0 in ps else ps))
        i += 1 + 2 * npulses
    return out, i


class _Edges:
    """Pulses built from symbols whose first edge may be forced (flags 0: an edge; 1: none; 2: to low; 3: to high)."""

    def __init__(self):
        self.p, self.level = [], 0

    def add(self, flags, ps):
        if not ps:
            return
        want = {0: self.level ^ 1, 1: self.level, 2: 0, 3: 1}[flags]
        if self.p and want == self.level:
            self.p[-1] += ps[0]
        else:
            self.p.append(ps[0])
        self.p += ps[1:]
        self.level = want ^ (len(ps) - 1) & 1
        if len(self.p) > MAX_PULSES:
            raise F.FormatError('generalised data: more than %d pulses' % MAX_PULSES)


def _pulse_blocks(p):
    """Edges -> TZX pulse blocks 0x12 / 0x13. A pulse over 65535 T-states is written as parts with a zero pulse between (the level
    turns twice): SkoolKit adds them up."""
    q = []
    for v in p:
        while v > 0xFFFF:
            q += [0xFFFF, 0]
            v -= 0xFFFF
        q.append(v)
    out, i = bytearray(), 0
    while i < len(q):
        j = i
        while j < len(q) and q[j] == q[i] and j - i < 0xFFFF:
            j += 1
        if j - i > 8:
            out += struct.pack('<BHH', 0x12, q[i], j - i)
            i = j
            continue
        run = [q[i]]
        i += 1
        while i < len(q) and len(run) < 255 and not (len(q) - i > 8 and len(set(q[i:i + 9])) == 1):
            run.append(q[i])
            i += 1
        out += bytes([0x13, len(run)]) + struct.pack('<%dH' % len(run), *run)
    return bytes(out)


def generalised(b):
    """The body of a 0x19 block (after its length) -> the TZX blocks that play the same."""
    if len(b) < 14:
        raise F.FormatError('generalised data: cut short')
    pause, totp, npp, asp, totd, npd, asd = struct.unpack_from('<HIBBIBB', b)
    asp, asd = asp or 256, asd or 256
    if not totp and not totd or totp > MAX_PULSES or totd > MAX_PULSES * 8:
        raise F.FormatError('generalised data: nothing usable in it')
    i, e = 14, _Edges()
    if totp:
        syms, i = _symbols(b, i, asp, npp)
        if i + 3 * totp > len(b):
            raise F.FormatError('generalised data: its pilot is cut short')
        for k in range(totp):
            s, rep = struct.unpack_from('<BH', b, i + 3 * k)
            if s >= asp:
                raise F.FormatError('generalised data: symbol %d of %d' % (s, asp))
            if syms[s][0] == 0 and rep * len(syms[s][1]) > 0:
                if len(e.p) + rep * len(syms[s][1]) > MAX_PULSES:
                    raise F.FormatError('generalised data: more than %d pulses' % MAX_PULSES)
                e.p += syms[s][1] * rep
                e.level ^= rep * len(syms[s][1]) & 1
            else:
                for _ in range(rep):
                    e.add(*syms[s])
        i += 3 * totp
    out = b''
    if totd:
        syms, i = _symbols(b, i, asd, npd)
        nb = max(1, (asd - 1).bit_length())
        size = (nb * totd + 7) // 8
        data = b[i:i + size]
        if len(data) != size:
            raise F.FormatError('generalised data: %d of %d data bytes' % (len(data), size))
        if asd == 2 and all(f == 0 and len(ps) == 2 and ps[0] == ps[1] for f, ps in syms):
            out = _pulse_blocks(e.p) + struct.pack('<BHHBH', 0x14, syms[0][1][0], syms[1][1][0], totd % 8 or 8, pause) + \
                struct.pack('<I', size)[:3] + data
            return out
        v = int.from_bytes(data, 'big')
        total = size * 8
        for k in range(totd):
            s = v >> (total - nb * (k + 1)) & ((1 << nb) - 1)
            if s >= asd:
                raise F.FormatError('generalised data: symbol %d of %d' % (s, asd))
            e.add(*syms[s])
    return _pulse_blocks(e.p) + (struct.pack('<BH', 0x20, pause) if pause else b'')


def recording(b):
    """The body of a 0x18 block (after its length) -> the TZX blocks that play the same."""
    if len(b) < 10:
        raise F.FormatError('CSW block: cut short')
    pause, rate, comp, count = F._w(b, 0), int.from_bytes(b[2:5], 'little'), b[5], struct.unpack_from('<I', b, 6)[0]
    if comp not in (1, 2):
        raise F.FormatError('CSW block: compression type %d is not known' % comp)
    body = F.inflate(b[10:], MAX_PULSES, 'CSW block') if comp == 2 else b[10:]
    return _pulse_blocks(scale(rle(body, count), rate)) + (struct.pack('<BH', 0x20, pause) if pause else b'')


def tzx_walk(d):
    """[(id, body offset, end)] of a .tzx up to its end, an unknown block or a cut; -> (blocks, '' or why it ended early)."""
    out, i = [], 10
    while i < len(d):
        t = d[i]
        if t not in TZX_HEAD:
            return out, 'unknown TZX block 0x%02X at offset %d' % (t, i)
        head, at, size, per = TZX_HEAD[t]
        if i + 1 + head > len(d):
            return out, 'truncated TZX block 0x%02X' % t
        n = head + (int.from_bytes(d[i + 1 + at:i + 1 + at + size], 'little') * per if at is not None else 0)
        if i + 1 + n > len(d):
            return out, 'truncated TZX block 0x%02X' % t
        out.append((t, i + 1, i + 1 + n))
        i += 1 + n
    return out, ''


def normal(d):
    """-> (kind 'tap' / 'tzx' / 'pzx', bytes, [notes]) of a tape's bytes; FormatError for a damaged .csw."""
    if d[:4] == b'PZXT':
        return 'pzx', d, []
    if d[:23] == b'Compressed Square Wave\x1a':
        p, level = csw_pulses(d)
        blocks, clean = rom_blocks(p)
        if clean:
            return 'tap', b''.join(struct.pack('<H', len(b)) + b for b in blocks), [
                'CSW: %d blocks at the ROM\'s speed, every checksum right' % len(blocks)]
        good = sum(1 for b in blocks if len(b) > 1 and not F._xor(b))
        return 'pzx', pzx(p, level), ['CSW: played as recorded, %d edges; %d of %d ROM blocks have a right checksum, the rest was not checked' % (
            len(p), good, len(blocks))]
    if d[:8] != b'ZXTape!\x1a':
        return 'tap', d, []
    blocks, _ = tzx_walk(d)
    if not any(t in (0x18, 0x19) for t, _, _ in blocks):
        return 'tzx', d, []
    if any(t in (0x23, 0x26, 0x28) for t, _, _ in blocks):
        return 'tzx', d, ['generalised data beside jump blocks: left as it is']      # they count blocks: a rewrite would move their targets
    out, notes, done, at = bytearray(d[:10]), [], 0, 10
    for n, (t, i, end) in enumerate(blocks, 1):
        if t in (0x18, 0x19):
            try:
                out += (recording if t == 0x18 else generalised)(d[i + 4:end])
                done += 1
            except F.FormatError as e:
                notes.append('block %d (0x%02X): %s' % (n, t, e))
                out += d[i - 1:end]
        else:
            out += d[i - 1:end]
        at = end
    if done:
        notes.insert(0, '%d generalised / recorded block(s) rewritten as pulses and data' % done)
    return 'tzx', bytes(out + d[at:]), notes


def pzx_data(d):
    """The data blocks of a .pzx -> ([(kind 'std' / 'turbo', bytes)], '' or why the walk ended early)."""
    out, i, std = [], 0, False
    while i + 8 <= len(d):
        t, n = d[i:i + 4], struct.unpack_from('<I', d, i + 4)[0]
        b = d[i + 8:i + 8 + n]
        if len(b) < n:
            return out, 'truncated PZX block %s' % t.decode('latin-1')
        if t == b'DATA':
            if n < 8:
                return out, 'truncated PZX block DATA'
            bits = struct.unpack_from('<I', b)[0] & 0x7FFFFFFF
            data = b[8 + 2 * (b[6] + b[7]):]
            if len(data) < (bits + 7) // 8:
                return out, 'truncated PZX block DATA'
            rom = b[8:8 + 2 * (b[6] + b[7])] == struct.pack('<4H', 855, 855, 1710, 1710)
            out.append(('std' if std and rom else 'turbo', data[:(bits + 7) // 8]))
        std = t == b'PULS' and b[-4:] == struct.pack('<HH', 667, 735)
        i += 8 + n
    return out, '' if i == len(d) else 'truncated PZX block'


# ------------------------------------------------------------------------------------------- self check (made-up tapes)

def made_edges(blocks, pilot=3223):
    """The edges the ROM saves for these blocks (flag and checksum included), a gap after each."""
    p = []
    for b in blocks:
        p += [PILOT] * pilot + [667, 735]
        for v in b:
            for k in range(8):
                p += [1710 if v << k & 0x80 else 855] * 2
        p.append(CPU)
    return p


def made_csw(p, version=2, comp=2, rate=44100):
    import zlib
    samples, at, t = [], 0, 0
    for v in p:
        at += v
        e = round(at * rate / CPU)
        samples.append(e - t)
        t = e
    body = b''.join(bytes([s]) if 0 < s < 256 else b'\0' + struct.pack('<I', s) for s in samples)
    if version == 1:
        return b'Compressed Square Wave\x1a\x01\x01' + struct.pack('<HBB', rate, 1, 0) + bytes(3) + body
    return b'Compressed Square Wave\x1a\x02\x00' + struct.pack('<IIBBB', rate, len(samples), comp, 0, 0) + bytes(16) + (
        zlib.compress(body) if comp == 2 else body)


def made_generalised(data, zero=(855, 855), one=(1710, 1710), pause=1000):
    """A TZX 0x19 block: ROM pilot and sync as symbols, the data with these pulses per bit."""
    n = max(len(zero), len(one))
    b = struct.pack('<HIBBIBB', pause, 2, 2, 2, len(data) * 8, n, 2) + struct.pack('<BHH', 0, PILOT, 0) + struct.pack('<BHH', 0, 667, 735) + \
        struct.pack('<BHBH', 0, 3223, 1, 1)
    for s in (zero, one):
        b += b'\0' + struct.pack('<%dH' % n, *(s + (0,) * (n - len(s))))
    return b'\x19' + struct.pack('<I', len(b) + len(data)) + b + data


def selfcheck():
    """Made-up tapes: a CSW of ROM blocks (each version and compression) gives those blocks back; one with a bad checksum or another speed stays
    edges; a generalised block plays the same edges as the standard one it was made from, with even and uneven bits; damaged ones
    are refused or left in place. -> failures"""
    from skoolkit.tape import get_edges, parse_pzx, parse_tzx
    from .tape2snap import CODE, _tape, _tzx, _xor
    bad = []
    tap = _tape(CODE)
    blocks = F.tap_blocks(tap)
    p = made_edges(blocks)
    for v, c in ((1, 1), (2, 1), (2, 2)):
        k, d, notes = normal(made_csw(p, v, c))
        if (k, d) != ('tap', tap):
            bad.append('CSW version %d compression %d: %s %s' % (v, c, k, notes))
    wrong = [blocks[0], blocks[1][:-1] + bytes([blocks[1][-1] ^ 1])]
    for name, edges in (('bad checksum', made_edges(wrong)), ('turbo', [v * 2 // 3 for v in p])):
        k, d, notes = normal(made_csw(edges))
        if k != 'pzx' or 'played as recorded' not in notes[0]:
            bad.append('CSW %s: %s %s' % (name, k, notes))
            continue
        for b in (bk := parse_pzx(d).blocks):
            b.keys = None
        got = get_edges([b for b in bk if b.timings])[0]
        want = [0]
        for x in csw_pulses(made_csw(edges))[0]:
            want.append(want[-1] + x)
        if got[:len(want) - 1] != want[:-1]:            # the last gap is not an edge that matters
            bad.append('CSW %s: the edges differ' % name)

    def edges_of(tzx):
        bl = [b for b in parse_tzx(tzx, info=False, timings=True).blocks if b.timings]
        for b in bl:
            b.keys = None
        if any(b.timings.error for b in bl):
            return None
        return get_edges(bl)[0]
    head = b'ZXTape!\x1a\x01\x14'
    body = b'\xff' + CODE
    body += bytes([_xor(body)])
    std = head + b'\x10\xe8\x03' + struct.pack('<H', len(body)) + body
    k, d, notes = normal(head + made_generalised(body))
    if k != 'tzx' or edges_of(d) != edges_of(std) or b'\x14' not in d:
        bad.append('generalised data, even bits: %s' % notes)
    k, d, notes = normal(head + made_generalised(body, (800, 900), (1700, 1720, 100)))
    e = edges_of(d)
    want, bits = [], ''.join(format(v, '08b') for v in body)
    for x in bits:
        want += (1700, 1720, 100) if x == '1' else (800, 900)
    got = [b - a for a, b in zip(e, e[1:])] if e else []
    if got[3225:3225 + len(want)] != want:
        bad.append('generalised data, uneven bits: %s' % notes)
    csw18 = made_csw(p)
    b18 = struct.pack('<H', 0) + (44100).to_bytes(3, 'little') + b'\x02' + csw18[0x1D:0x21] + csw18[0x34:]
    k, d, notes = normal(head + b'\x18' + struct.pack('<I', len(b18)) + b18)
    e = edges_of(d)
    if not e or abs(e[-1] - sum(p)) > 200:
        bad.append('CSW block in a TZX: %s' % notes)
    if normal(_tzx(tap)) != ('tzx', _tzx(tap), []) or normal(tap) != ('tap', tap, []):
        bad.append('a tape that needs nothing was changed')
    g = made_generalised(body)
    cut = head + b'\x19' + struct.pack('<I', len(g) - 5 - 9) + g[5:-9]
    if normal(cut)[1] != cut or not normal(cut)[2]:
        bad.append('a damaged generalised block was not left in place: %s' % (normal(cut)[2],))
    c = made_csw(p)
    for n in list(range(23, 80)) + list(range(80, len(c), 97)):
        for x in (c[:n], c[:n] + bytes([c[n] ^ 0x5A]) + c[n + 1:]):
            why = F.refuses(normal, x)
            if why and why.startswith('CRASH'):
                bad.append('CSW damaged at %d: %s' % (n, why))
    g = head + g
    for n in range(10, len(g)):
        for x in (g[:n], g[:n] + bytes([g[n] ^ 0x5A]) + g[n + 1:]):
            why = F.refuses(normal, x)
            if why:
                bad.append('TZX damaged at %d: %s' % (n, why))
    return bad
