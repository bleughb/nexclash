"""Disk and cartridge images read as files: `read(kind, data)` -> Disk (standard library only, nothing is run).

- TR-DOS (.trd, .scl, .fdi, .udi, one Hobeta file, or a TR-DOS disk in a .dsk)   catalogue, files, and any sector by track and number
- +3DOS (.dsk, standard and extended)   the CP/M directory, PLUS3DOS headers with their checksum, the boot sector's own start flag
- +D / DISCiPLE (.mgt, .img)   files and the 48K / 128K snapshots it saves (type 5 and 9); the image's side order is settled by which
  one makes the directory's sector chains hold
- Opus Discovery (.opd), Microdrive (.mdr)   files with their 7 / 9 byte headers
Checked where the format has something to check: SCL sum, Hobeta header sum, FDI / DSK / UDI sector error flags and CRCs, PLUS3DOS and
Microdrive sums, sector chains and header lengths. What fails is in Disk.damaged; a file built on a damaged sector is marked, never
passed over in silence. Copy-protected layouts (odd sector sizes or numbers) are named in Disk.odd: the caller refuses them."""
import binascii
import struct

from . import formats as F

BASIC, NUMBERS, CHARS, CODE, OTHER = 0, 1, 2, 3, 9


class File:
    """One file: name (as stored, spaces off), kind, data, start (CODE), line (autostart or None), prog (program without its
    variables), sector (TR-DOS: logical number of the first one), good (every sector read right)."""

    def __init__(self, name, kind, data, start=0, line=None, prog=None, sector=None, good=True):
        self.name, self.kind, self.data, self.start, self.line = name, kind, bytes(data), start, line
        self.prog, self.sector, self.good = len(self.data) if prog is None else prog, sector, good

    def shown(self):
        return '"%s"%s' % (self.name.decode('latin-1').encode('ascii', 'replace').decode(), {CODE: ' CODE %d,%d' % (self.start, len(self.data)),
                                                                                              BASIC: ' BASIC'}.get(self.kind, ''))


class Disk:
    def __init__(self, system):
        self.system = system                    # 'TR-DOS', '+3DOS', '+D', 'Opus', 'Microdrive'
        self.files, self.states = [], []        # states: [(name, formats.State)]
        self.sectors = None                     # TR-DOS: {logical number: 256 bytes}
        self.damaged, self.odd, self.boots = [], [], False


def _name(b):
    return bytes(c for c in b).rstrip(b' \0')


# ------------------------------------------------------------------------------------------- TR-DOS

def _trd_file(e, body, sector, good=True):
    """A 16-byte catalogue entry (14 in an .scl) and the file's sectors -> File."""
    name, t, start, length = _name(e[:8]), e[8:9], F._w(e, 9), F._w(e, 11)
    if t == b'B':                               # start = program and variables, length = the program; the autostart line follows
        total, prog = start, length
        if prog > total or total > len(body):
            total = prog = min(length, len(body))
        line = None
        if body[total:total + 2] == b'\x80\xaa':
            line = F._w(body, total + 2) if total + 4 <= len(body) else None
        return File(name, BASIC, body[:total], line=line if line is not None and line < 10000 else None, prog=prog, sector=sector, good=good)
    if t == b'C':
        n = length if 0 < length <= len(body) else len(body)
        return File(name, CODE, body[:n], start=start, sector=sector, good=good)
    f = File(name, OTHER, body, start=start, sector=sector, good=good)
    f.type = t
    return f


def _trdos(sectors, damaged):
    """{logical sector: 256 bytes} -> Disk."""
    disk = Disk('TR-DOS')
    disk.sectors, disk.damaged = sectors, damaged
    for i in range(128):
        s = sectors.get(i // 16)
        if s is None:
            raise F.FormatError('TR-DOS: the catalogue is not all there (sector %d)' % (i // 16 + 1))
        e = s[i % 16 * 16:i % 16 * 16 + 16]
        if not e[0]:
            break
        if e[0] == 1 or not e[13]:
            continue                            # deleted, or empty
        first = e[15] * 16 + e[14]
        got = [sectors.get(first + k) for k in range(e[13])]
        good = all(x is not None for x in got) and not any(first <= k < first + e[13] for k in damaged)
        disk.files.append(_trd_file(e, b''.join(x or bytes(256) for x in got), first, good))
        if not good:
            disk.odd.append('file %s has missing or damaged sectors' % disk.files[-1].shown())
    if not disk.files:
        raise F.FormatError('TR-DOS: the catalogue is empty')
    return disk


def trd(d):
    return _trdos({k: d[k * 256:k * 256 + 256] for k in range(len(d) // 256)}, [])


def scl(d):
    if len(d) < 9 or len(d) < 9 + 14 * d[8]:
        raise F.FormatError('.scl: cut short')
    n, at, disk, first, cat = d[8], 9 + 14 * d[8], {}, 16, bytearray()
    for i in range(n):
        e = d[9 + 14 * i:23 + 14 * i]
        body = d[at:at + 256 * e[13]]
        if len(body) != 256 * e[13]:
            raise F.FormatError('.scl: cut short in file %d of %d' % (i + 1, n))
        cat += e + bytes([first % 16, first // 16])
        for k in range(e[13]):
            disk[first + k] = body[256 * k:256 * k + 256]
        first, at = first + e[13], at + 256 * e[13]
    if n > 128 or first // 16 > 255:
        raise F.FormatError('.scl: more files than a disk holds')
    cat = bytes(cat).ljust(2048, b'\0')
    disk.update({k: cat[256 * k:256 * k + 256] for k in range(8)})
    disk.update({k: bytes(256) for k in range(9, 16)})
    disk[8] = bytes(0xE1) + bytes([first % 16, first // 16, 0x16, n, 0, 0, 0x10]) + bytes(24)
    r = _trdos(disk, [])
    if len(d) >= at + 4 and sum(d[:at]) & 0xFFFFFFFF != struct.unpack_from('<I', d, at)[0]:
        r.odd.append('the .scl file\'s own checksum is wrong')
    return r


def hobeta_set(parts):
    """Several Hobeta files (the first is the one asked for) as one disk, in that order."""
    disks = [hobeta(p) for p in parts[:128]]
    out, first = Disk('TR-DOS'), 16
    out.sectors = {k: bytes(256) for k in range(16)}
    for x in disks:
        f = x.files[0]
        for k in range(len(x.sectors)):
            out.sectors[first + k] = x.sectors[16 + k]
        f.sector, first = first, first + len(x.sectors)
        out.files.append(f)
        out.odd += x.odd
    return out


def hobeta(d):
    n = d[14] or d[13]                          # sectors, in the high byte of its word (some writers: the low one)
    body = d[17:17 + 256 * n] if n else d[17:]
    f = _trd_file(d[:13] + bytes(3), body, 16)
    disk = Disk('TR-DOS')
    disk.files, disk.sectors = [f], {16 + k // 256: body[k:k + 256].ljust(256, b'\0') for k in range(0, len(body), 256)}
    if n and len(d) < 17 + 256 * n and len(d) - 17 < (F._w(d, 11) if d[8:9] != b'B' else F._w(d, 9)):
        disk.odd.append('the Hobeta file is cut short')
    return disk


def _by_track(found, what):
    """{(cylinder, side, R): (N, data, good)} of a TR-DOS disk -> Disk. FormatError when it is not laid out as one."""
    sides = 2 if any(s for _, s, _ in found) else 1
    good = {k: v for k, v in found.items() if v[0] == 1 and 1 <= k[2] <= 16}
    if (0, 0, 1) not in good or (0, 0, 9) not in good or good[(0, 0, 9)][1][0xE7] != 0x10:
        raise F.FormatError('%s: not a TR-DOS disk (sectors of %s bytes on it)' % (what, ', '.join(
            str(128 << n) for n in sorted({v[0] for v in found.values()})) or 'no'))
    if good[(0, 0, 9)][1][0xE3] in (0x18, 0x19):
        sides = 1
    sec, damaged = {}, []
    for (c, s, r), (_, data, ok) in good.items():
        n = (c * sides + s) * 16 + r - 1
        sec[n] = data
        if not ok:
            damaged.append(n)
    disk = _trdos(sec, sorted(damaged))
    other = len(found) - len(good)
    if other:
        disk.extra = other                      # sectors TR-DOS itself cannot read: only the game's own disk code would
    return disk


def fdi(d):
    if len(d) < 14:
        raise F.FormatError('.fdi: cut short')
    cyls, heads, _, data_at, extra = struct.unpack_from('<5H', d, 4)
    i, found = 14 + extra, {}
    for c in range(cyls):
        for h in range(heads):
            if i + 7 > len(d):
                raise F.FormatError('.fdi: cut short in the track list')
            at, n = struct.unpack_from('<I', d, i)[0], d[i + 6]
            i += 7
            for _ in range(n):
                if i + 7 > len(d):
                    raise F.FormatError('.fdi: cut short in the track list')
                _, _, r, size, flags, off = struct.unpack_from('<5BH', d, i)
                i += 7
                a, ln = data_at + at + off, 128 << (size & 7)
                if flags & 0x40:
                    continue                    # an address mark with no data
                if a + ln > len(d):
                    raise F.FormatError('.fdi: cut short in cylinder %d' % c)
                found[(c, h, r)] = (size, d[a:a + ln], bool(flags >> min(size, 5) & 1))
    return _by_track(found, '.fdi')


def udi(d):
    """An .udi: raw MFM tracks; sectors are found by their marks and judged by their CRCs."""
    if d[:4] == b'udi!':
        d = d[:16] + F.inflate(d[16:], F.MAX_FILE, '.udi')
    if len(d) < 16 or d[8]:
        raise F.FormatError('.udi: version not known')
    i, found = 16 + struct.unpack_from('<I', d, 12)[0], {}
    for c in range(d[9] + 1):
        for h in range(d[10] + 1):
            if i + 3 > len(d) or d[i]:
                raise F.FormatError('.udi: cylinder %d side %d is cut short or not an MFM track' % (c, h))
            n = F._w(d, i + 1)
            t, marks = d[i + 3:i + 3 + n], d[i + 3 + n:i + 3 + n + (n + 7) // 8]
            if len(marks) < (n + 7) // 8:
                raise F.FormatError('.udi: cut short in cylinder %d' % c)
            i += 3 + n + len(marks)
            tt, head = t + t[:1100], None
            for k in range(n):
                if t[k] != 0xA1 or not marks[k >> 3] >> (k & 7) & 1 or (k + 1 < n and t[k + 1] == 0xA1):
                    continue                    # the last of the three marked A1 bytes
                if tt[k + 1] == 0xFE:
                    b = tt[k + 2:k + 8]
                    head = b if len(b) == 6 and binascii.crc_hqx(b'\xa1\xa1\xa1\xfe' + b, 0xFFFF) == 0 else None
                elif tt[k + 1] in (0xF8, 0xFB) and head:
                    ln = 128 << (head[3] & 3)
                    b = tt[k + 2:k + 4 + ln]
                    ok = len(b) == ln + 2 and binascii.crc_hqx(b'\xa1\xa1\xa1' + tt[k + 1:k + 2] + b, 0xFFFF) == 0
                    found[(c, h, head[2])] = (head[3], b[:ln].ljust(ln, b'\0'), ok)
                    head = None
    return _by_track(found, '.udi')


# ------------------------------------------------------------------------------------------- .dsk

def dsk_sectors(d):
    """-> ({(cylinder, side, R): (N, data, good)}, [(cylinder, side, [R in track order])])."""
    if len(d) < 256:
        raise F.FormatError('.dsk: cut short')
    ext, tracks, sides = d[:8] == b'EXTENDED', d[0x30], d[0x31]
    if not 1 <= tracks <= 90 or sides not in (1, 2):
        raise F.FormatError('.dsk: %d tracks, %d sides' % (tracks, sides))
    at, found, order = 256, {}, []
    for n in range(tracks * sides):
        size = (d[0x34 + n] if 0x34 + n < 256 else 0) * 256 if ext else F._w(d, 0x32)
        if not size:
            continue                            # an unformatted track
        t = d[at:at + size]
        at += size
        if t[:10] != b'Track-Info':
            if not t:
                break                           # the image ends before its track count: what is missing shows when read
            raise F.FormatError('.dsk: track %d has no header' % n)
        i, rs = 256, []
        for k in range(min(t[0x15], 29)):
            _, _, r, nn, st1, st2, ln = struct.unpack_from('<6BH', t, 0x18 + 8 * k)
            ln = ln if ext else 128 << (t[0x14] & 7)
            want = 128 << (nn & 7)
            body = t[i:i + ln]
            i += ln
            rs.append(r)
            found[(t[0x10], t[0x11], r)] = (nn, body[:want].ljust(want, b'\0'), len(body) >= want and not (st1 | st2) & 0x20)
        order.append((t[0x10], t[0x11], rs))
    return found, order


def dsk(d):
    found, order = dsk_sectors(d)
    try:
        return _by_track(found, '.dsk')
    except F.FormatError:
        pass
    if not order or not order[0][2]:
        raise F.FormatError('.dsk: track 0 cannot be read')
    disk = Disk('+3DOS')
    r0 = min(order[0][2])
    boot = found[(0, 0, r0)][1] if (0, 0, r0) in found else b''
    if len(boot) != 512:
        raise F.FormatError('.dsk: not a +3DOS disk (sectors of %d bytes)' % len(boot))
    reserved, block, dirblocks, nsec, both = {0x41: 2, 0xC1: 0}.get(r0, 1), 1024, 2, 9, 1
    if r0 == 1 and boot[0] in (0, 3) and 1 <= boot[3] <= 18 and boot[4] == 2 and 3 <= boot[6] <= 5:
        reserved, block, dirblocks, nsec, both = boot[5], 128 << boot[6], boot[7], boot[3], boot[1] & 3
    disk.boots = r0 == 1 and sum(boot) & 255 == 3
    for c, s, rs in order:
        if any(found[(c, s, r)][0] != 2 for r in rs) or len(rs) != nsec or len(set(rs)) != len(rs):
            disk.odd.append('track %d side %d is not a standard +3 track' % (c, s))
    cyls = max(c for c, _, _ in order) + 1
    logical = [(c, s) for c in range(cyls) for s in range(2)] if both else [(c, 0) for c in range(cyls)]
    if both == 2:
        logical = [(c, 0) for c in range(cyls)] + [(c, 1) for c in reversed(range(cyls))]
    if not any(s for _, s, _ in order):
        logical = [(c, 0) for c in range(cyls)]

    def sector(n):
        c, s = logical[reserved + n // nsec] if reserved + n // nsec < len(logical) else (-1, 0)
        x = found.get((c, s, r0 + n % nsec))
        return x if x and x[0] == 2 else (2, None, False)
    per = block // 512
    wide = (len(logical) - reserved) * nsec // per > 255
    ents, good = {}, {}
    raw = b''.join(sector(k)[1] or b'\xe5' * 512 for k in range(dirblocks * per))
    for i in range(0, len(raw), 32):
        e = raw[i:i + 32]
        if e[0] > 15 or not all(32 <= c & 0x7F < 127 for c in e[1:12]):
            continue
        blocks = list(struct.unpack('<8H', e[16:])) if wide else list(e[16:])
        ents.setdefault((e[0], bytes(c & 0x7F for c in e[1:12])), []).append((e[12] + 32 * e[14], [b for b in blocks if b]))
    for (user, name), parts in ents.items():
        body, ok = bytearray(), True
        for _, blocks in sorted(parts, key=lambda p: p[0]):
            for b in blocks:
                for k in range(per):
                    _, x, fine = sector(b * per + k)
                    ok = ok and fine
                    body += x or bytes(512)
        shown = _name(name[:8]) + (b'.' + _name(name[8:]) if _name(name[8:]) else b'')
        good[shown] = ok
        if body[:8] == b'PLUS3DOS' and len(body) >= 128 and sum(body[:127]) & 255 == body[127]:
            t, ln, p1, p2 = body[15], F._w(body, 16), F._w(body, 18), F._w(body, 20)
            ok = ok and 128 + ln <= len(body)
            data = body[128:128 + ln]
            if t == BASIC:
                f = File(shown, BASIC, data, line=p1 if p1 < 10000 else None, prog=min(p2, ln), good=ok)
            else:
                f = File(shown, t if t in (NUMBERS, CHARS, CODE) else OTHER, data, start=p1, good=ok)
        else:
            f = File(shown, OTHER, body, good=ok)
        disk.files.append(f)
        if not ok:
            disk.odd.append('file %s has missing or damaged sectors' % f.shown())
    if not disk.files:
        raise F.FormatError('.dsk: no +3DOS directory on it%s' % (' (it starts from its own boot sector)' if disk.boots else ''))
    return disk


# ------------------------------------------------------------------------------------------- +D / DISCiPLE

def _mgt_state(e, body, is128):
    """A +D snapshot file: the registers are in the directory entry, AF and PC on the program's own stack."""
    s = F.State('128K' if is128 else '48K')
    iy, ix, de2, bc2, hl2, af2, de, bc, hl, ir, sp = struct.unpack_from('<11H', e, 220)
    if is128:
        s.out7ffd = body[0]
        s.banks = {k: body[1 + k * F.PAGE:1 + (k + 1) * F.PAGE] for k in range(8)}
    else:
        s.banks = {5: body[:F.PAGE], 2: body[F.PAGE:2 * F.PAGE], 0: body[2 * F.PAGE:3 * F.PAGE]}

    def word(a):
        def at(x):
            return s.banks[{1: 5, 2: 2, 3: s.out7ffd & 7}[x >> 14]][x & 0x3FFF] if x >= 0x4000 else 0
        return at(a & 0xFFFF) | at(a + 1 & 0xFFFF) << 8
    if not 0x4000 <= sp <= 0xFFFA:
        raise F.FormatError('+D snapshot: its stack is at %d' % sp)
    r, af, pc = word(sp), word(sp + 2), word(sp + 4)
    s.regs = {'a': af >> 8, 'f': af & 255, 'bc': bc, 'de': de, 'hl': hl, '^a': af2 >> 8, '^f': af2 & 255, '^bc': bc2, '^de': de2, '^hl': hl2,
              'ix': ix, 'iy': iy, 'sp': sp + 6 & 0xFFFF, 'pc': pc, 'i': ir >> 8, 'r': r >> 8}
    s.im = 1 if ir >> 8 in (0, 0x3F) else 2             # the rule the system itself restores by
    s.iff1 = s.iff2 = r >> 2 & 1
    return s


def mgt(d):
    if len(d) not in (819200, 409600):
        raise F.FormatError('.mgt: %d bytes: not a whole +D disk (cut short?)' % len(d))
    tracks = len(d) // 10240
    best = None
    for order in ('mgt', 'img'):
        def sec(t, s):
            c, side = t & 127, t >> 7
            if not 1 <= s <= 10 or c >= tracks:
                return None
            n = (c * 2 + side if order == 'mgt' else side * tracks + c) * 10 + s - 1
            return d[n * 512:n * 512 + 512]
        disk, bad = Disk('+D'), 0
        for i in range(80):
            e = sec(i // 20, i % 20 // 2 + 1)[i % 2 * 256:][:256]
            t = e[0] & 0x3F
            if not t:
                continue
            body, at, left, fault = bytearray(), (e[13], e[14]), e[11] << 8 | e[12], ''
            while left and not fault:
                x = sec(*at)
                if x is None or left > 1600:
                    fault = 'its sector chain breaks'
                    break
                body += x[:510]
                at, left = (x[510], x[511]), left - 1
            name = _name(e[1:11])
            try:
                if fault:
                    raise F.FormatError(fault)
                if t in (5, 9):
                    need = 49152 if t == 5 else 131073
                    if len(body) < need:
                        raise F.FormatError('%d of %d bytes' % (len(body), need))
                    disk.states.append((name, _mgt_state(e, bytes(body), t == 9)))
                    continue
                if t in (1, 2, 3, 4, 7):
                    kind, ln, p1, p2, line = struct.unpack_from('<B4H', body) if len(body) >= 9 else (255, 0, 0, 0, 0)
                    if kind > 3 or 9 + ln > len(body):
                        raise F.FormatError('its header does not fit it')
                    f = File(name, kind, body[9:9 + ln], start=p1, prog=min(p2, ln))
                    if kind == BASIC:
                        f.line = line if line < 10000 else None
                    disk.files.append(f)
                    continue
                disk.files.append(File(name, OTHER, body))
            except F.FormatError as x:
                bad += 1
                disk.odd.append('file "%s": %s' % (name.decode('latin-1'), x))
        if disk.files or disk.states:
            if best is None or bad < best[0]:
                best = (bad, disk)
    if best is None:
        raise F.FormatError('.mgt: no file on it can be read')
    return best[1]


# ------------------------------------------------------------------------------------------- Opus Discovery, Microdrive

def opd(d):
    disk = Disk('Opus')
    for i in range(1, 112):                     # entry 0 is the catalogue itself; blocks count from the second sector
        e = d[256 + 16 * i:272 + 16 * i]
        last, first, end = struct.unpack_from('<3H', e)
        if end == 0xFFFF or len(e) < 16:
            break
        size = (end - first) * 256 + (last & 255) + 1
        body = d[(first + 1) * 256:(first + 1) * 256 + size]
        name = _name(e[6:])
        if size <= 0 or len(body) != size:
            disk.odd.append('file "%s" lies outside the disk' % name.decode('latin-1'))
            continue
        t, ln, p1, p2 = struct.unpack_from('<B3H', body) if len(body) >= 7 else (255, 0, 0, 0)
        if t > 3 or 7 + ln != size:
            disk.files.append(File(name, OTHER, body))
        elif t == BASIC:
            disk.files.append(File(name, BASIC, body[7:], line=p1 if p1 < 10000 else None, prog=min(p2, ln)))
        else:
            disk.files.append(File(name, t, body[7:], start=p1))
    if not disk.files:
        raise F.FormatError('.opd: no files on it')
    return disk


def mdr(d):
    disk, parts = Disk('Microdrive'), {}
    for i in range(0, len(d) - 542, 543):
        s = d[i:i + 543]
        flag, num, ln, name = s[15], s[16], F._w(s, 17), s[19:29]
        if not s[0] & 1 or sum(s[:14]) % 255 != s[14] or not ln and not flag & 2 or sum(s[15:29]) % 255 != s[29]:
            continue                            # unused or unreadable
        if ln > 512 or not any(name):
            continue
        parts.setdefault(bytes(name), {})[num] = (s[30:30 + ln], sum(s[30:542]) % 255 == s[542], flag & 2, flag & 4)
    for name, recs in parts.items():
        n = max(recs) + 1
        good = all(k in recs and recs[k][1] for k in range(n)) and bool(recs[n - 1][2])
        body = b''.join(recs[k][0] if k in recs else bytes(512) for k in range(n))
        f = File(_name(name), OTHER, body, good=good)
        if recs.get(0, (0, 0, 0, 0))[3] and len(body) >= 9:
            t, ln, p1, p2, line = struct.unpack_from('<B4H', body)
            if t <= 3:
                f = File(_name(name), t, body[9:9 + ln], start=p1, prog=min(p2, ln), good=good and 9 + ln <= len(body))
                if t == BASIC:
                    f.line = line if line < 10000 else None
        disk.files.append(f)
        if not f.good:
            disk.odd.append('file %s has missing or damaged records' % f.shown())
    if not disk.files:
        raise F.FormatError('.mdr: no file on it can be read')
    return disk


READERS = {'trd': trd, 'scl': scl, 'hobeta': hobeta, 'fdi': fdi, 'udi': udi, 'dsk': dsk, 'mgt': mgt, 'opd': opd, 'mdr': mdr}


def read(kind, data):
    """-> Disk; FormatError with the reason."""
    try:
        return READERS[kind](data)
    except (IndexError, struct.error):
        raise F.FormatError('.%s: damaged or cut short' % kind)
