"""What is this file, and what is in it: the one reader for the Spectrum file types people have (standard library only).
`python -m nexclash.formats FILE` prints the type, the machine it was made on and what it holds.

- identify   by content (signatures, checksums, block walks that end exactly at the file's end); the extension only settles what
             content cannot (.img / .mgt sector order). A file nothing here fits is refused, never guessed.
- containers .zip and .gz: members listed and unpacked in memory with limits (count, size, ratio); nothing is written or run.
- snapshots  .z80 .sna .szx are SkoolKit's to read; here: the checks before it (sizes, bounded decompression), the machine they
             were made on (`made_on`: hardware, 7FFD, 1FFD), .slt (a .z80 with levels behind it) and .sp, and relabel().
- recordings .rzx: the blocks, the start state inside, relabel_rzx().
Every reader is bounds-checked: a truncated or odd file raises FormatError with one plain sentence. nexclash/startstate.py turns
what is found here into a start state the toolkit runs."""
import io
import os
import struct
import sys
import zipfile
import zlib

MAX_FILE = 16 << 20             # a Spectrum file is far smaller (a CSW or UDI of a long tape or disk is the largest)
MAX_MEMBER = 16 << 20           # one unpacked member of a container
MAX_MEMBERS = 500
PAGE = 16384
SNAPSHOTS = ('z80', 'sna', 'szx', 'sp', 'slt')
TAPES = ('tap', 'tzx', 'pzx', 'csw')
DISKS = ('trd', 'scl', 'hobeta', 'fdi', 'udi', 'dsk', 'mgt', 'opd', 'mdr')
CONTAINERS = ('zip', 'gz')
WHAT = {'z80': 'a .z80 snapshot', 'sna': 'a .sna snapshot', 'szx': 'an .szx snapshot', 'sp': 'an .sp snapshot',
        'slt': 'an .slt file (a .z80 snapshot with level data behind it)', 'rzx': 'an .rzx recording', 'tap': 'a .tap tape',
        'tzx': 'a .tzx tape', 'pzx': 'a .pzx tape', 'csw': 'a .csw tape recording', 'wav': 'a .wav sound recording',
        'zip': 'a .zip archive', 'gz': 'a .gz archive', 'trd': 'a TR-DOS disk image (.trd)', 'scl': 'a TR-DOS file set (.scl)',
        'hobeta': 'one TR-DOS file (Hobeta, .$x)', 'fdi': 'an .fdi disk image', 'udi': 'a .udi disk image',
        'dsk': 'a .dsk disk image', 'mgt': 'a +D / DISCiPLE disk image (.mgt / .img)', 'opd': 'an Opus Discovery disk image (.opd)',
        'mdr': 'a Microdrive cartridge (.mdr)'}
NATIVE = ('z80', 'sna', 'szx')  # what every command takes as it is
LOAD_LINE = '`python nexclash.py load FILE -o GAME.z80` finds the game in it and writes its start state, or says why it cannot'
TAPE_LINE = ('%s is a tape, not a snapshot (%s). `python nexclash.py load TAPE -o GAME.z80` loads it (nexclash.tape2snap) and writes a '
             'snapshot of the loaded game; with a recording of the game, its start state does as well (`python nexclash.py load R.rzx`)')
ENC_BITS = 1                    # zip general purpose flag bit 0: encrypted


class FormatError(ValueError):
    """A file that cannot be read, with the reason in one sentence."""


def read_file(path):
    """The file's bytes; FormatError when it is no Spectrum file by its size."""
    try:
        size = os.path.getsize(path)
        if size > MAX_FILE:
            raise FormatError('%s is %d bytes: too large for a Spectrum file (limit %d)' % (os.path.basename(path), size, MAX_FILE))
        with open(path, 'rb') as f:
            return f.read()
    except OSError as e:
        raise FormatError('%s cannot be read: %s' % (os.path.basename(path), e.strerror or e))


def inflate(data, limit, what, raw=False):
    """zlib data unpacked, never more than `limit` bytes."""
    d = zlib.decompressobj(-15 if raw else 15)
    try:
        out = d.decompress(data, limit + 1)
    except zlib.error as e:
        raise FormatError('%s: damaged compressed data (%s)' % (what, e))
    if len(out) > limit:
        raise FormatError('%s: unpacks to more than %d bytes' % (what, limit))
    if not d.eof:
        raise FormatError('%s: the compressed data is cut short' % what)
    return out


def _w(d, i):
    return d[i] | d[i + 1] << 8


# ------------------------------------------------------------------------------------------- .z80 / .slt

Z80_V3 = {0: '48K', 1: '48K', 2: 'SamRam', 3: '48K', 4: '128K', 5: '128K', 6: '128K', 7: '+3', 8: '+3', 9: 'Pentagon', 10: 'Scorpion',
          11: 'Didaktik', 12: '+2', 13: '+2A', 14: 'TC2048', 15: 'TC2068', 128: 'TS2068'}
Z80_V2 = {**Z80_V3, 3: '128K', 4: '128K'}
SZX_ID = {0: '16K', 1: '48K', 2: '128K', 3: '+2', 4: '+2A', 5: '+3', 6: '+3e', 7: 'Pentagon', 8: 'TC2048', 9: 'TC2068', 10: 'Scorpion',
          11: 'Spectrum SE', 12: 'TS2068', 13: 'Pentagon 512', 14: 'Pentagon 1024', 15: '48K NTSC', 16: '128Ke'}
MODELLED = ('16K', '48K', '128K', '+2')         # what the toolkit's simulator is


def _unrle(d, i, end, size, what):
    """Z80 run-length data d[i:end] -> exactly `size` bytes."""
    out = bytearray()
    while i < end:
        b = d[i]
        if b == 0xED and i + 1 < end and d[i + 1] == 0xED:
            if i + 4 > end or not d[i + 2]:
                raise FormatError('%s: damaged compressed data at byte %d' % (what, i))
            out += bytes([d[i + 3]]) * d[i + 2]
            i += 4
        else:
            out.append(b)
            i += 1
        if len(out) > size:
            raise FormatError('%s: a memory page unpacks to more than %d bytes' % (what, size))
    if len(out) != size:
        raise FormatError('%s: a memory page unpacks to %d bytes, not %d' % (what, len(out), size))
    return bytes(out)


def z80_walk(d, what='.z80'):
    """Every page of a .z80, unpacked and checked -> dict(version, header length, pages {page: bytes}, end)."""
    if len(d) < 30:
        raise FormatError('%s: shorter than its header' % what)
    if _w(d, 6):
        if d[12] != 255 and d[12] & 0x20:
            end = len(d) - 4 if d[-4:] == b'\0\xed\xed\0' else len(d)
            ram = _unrle(d, 30, end, 3 * PAGE, what)
        else:
            ram = d[30:]
            if len(ram) != 3 * PAGE:
                raise FormatError('%s: holds %d bytes of memory, not 49152' % (what, len(ram)))
        return {'version': 1, 'head': 30, 'pages': {8: ram[:PAGE], 4: ram[PAGE:2 * PAGE], 5: ram[2 * PAGE:]}, 'end': len(d)}
    if len(d) < 32 or _w(d, 30) not in (23, 54, 55):
        raise FormatError('%s: not a known header' % what)
    head = i = 32 + _w(d, 30)
    pages = {}
    while i < len(d):
        if i + 3 > len(d):
            raise FormatError('%s: cut short in a page header' % what)
        n, page = _w(d, i), d[i + 2]
        if not n and not page:
            break                                       # the end mark of an .slt's snapshot part
        size = PAGE if n == 0xFFFF else n
        if i + 3 + size > len(d):
            raise FormatError('%s: cut short: page %d ends %d bytes past the file' % (what, page, i + 3 + size - len(d)))
        pages[page] = d[i + 3:i + 3 + PAGE] if n == 0xFFFF else _unrle(d, i + 3, i + 3 + n, PAGE, what)
        i += 3 + size
    if not pages:
        raise FormatError('%s: no memory in it' % what)
    return {'version': 2 if _w(d, 30) == 23 else 3, 'head': head, 'pages': pages, 'end': i}


def slt_split(d):
    """An .slt -> (the .z80 part, {level: length unpacked or stored}, other parts [(type, id, length)]). A .z80: (d, {}, [])."""
    w = z80_walk(d, '.slt')
    e = w['end']
    if e == len(d):
        return d, {}, []
    if d[e + 3:e + 6] != b'SLT':
        raise FormatError('.slt: %d bytes after the snapshot are not level data' % (len(d) - e))
    i, levels, other, total = e + 6, {}, [], 0
    while True:
        if i + 2 > len(d):
            raise FormatError('.slt: the level table is cut short')
        kind = _w(d, i)
        if not kind:
            i += 2
            break
        if i + 8 > len(d):
            raise FormatError('.slt: the level table is cut short')
        n = struct.unpack_from('<I', d, i + 4)[0]
        if kind == 1:
            levels[_w(d, i + 2)] = n
        else:
            other.append((kind, _w(d, i + 2), n))
        total += n
        i += 8
    if i + total > len(d) + 6:                          # (some writers count the table's end mark into the first part)
        raise FormatError('.slt: the level data is cut short (%d of %d bytes)' % (len(d) - i, total))
    return d[:e], levels, other


# ------------------------------------------------------------------------------------------- .szx, .sna, .sp

def szx_blocks(d):
    """[(id, data)] of an .szx, bounds-checked."""
    if d[:4] != b'ZXST' or len(d) < 8:
        raise FormatError('.szx: no header')
    out, i = [], 8
    while i < len(d):
        if i + 8 > len(d):
            raise FormatError('.szx: cut short in a block header')
        n = struct.unpack_from('<I', d, i + 4)[0]
        if i + 8 + n > len(d):
            raise FormatError('.szx: cut short: block %r ends past the file' % d[i:i + 4])
        out.append((d[i:i + 4].rstrip(b'\0').decode('latin-1'), d[i + 8:i + 8 + n]))
        i += 8 + n
    return out


def szx_check(d):
    """Every memory page unpacks to 16K (bounded: SkoolKit's own reader has no limit). -> the SPCR block"""
    spcr = None
    for bid, b in szx_blocks(d):
        if bid == 'RAMP':
            if len(b) < 3:
                raise FormatError('.szx: a memory page is cut short')
            page = inflate(b[3:], PAGE, '.szx page %d' % b[2]) if b[0] & 1 else b[3:]
            if len(page) != PAGE:
                raise FormatError('.szx: memory page %d holds %d bytes, not 16384' % (b[2], len(page)))
        elif bid == 'SPCR':
            spcr = b
    if spcr is None or len(spcr) < 4:
        raise FormatError('.szx: no machine state (SPCR) in it')
    return spcr


SNA_SIZES = (49179, 131103, 147487)
SP_HEAD = struct.Struct('<2sHH' + 'H' * 16)     # 'SP', length, start, then the 16 words below


def sp_state(d):
    """An .sp snapshot (48K; a 38-byte header, then the memory) -> State."""
    if d[:2] != b'SP' or len(d) < 38:
        raise FormatError('.sp: no header')
    f = SP_HEAD.unpack_from(d)
    n, start = f[1], f[2]
    bc, de, hl, af, ix, iy, bc2, de2, hl2, af2, _, sp, pc, _, _, status = f[3:19]
    if len(d) != 38 + n or start < 0x4000 or start + n > 0x10000:
        raise FormatError('.sp: the header names %d bytes at %d, the file holds %d' % (n, start, len(d) - 38))
    ram = bytearray(3 * PAGE)
    ram[start - 0x4000:start - 0x4000 + n] = d[38:]
    s = State('48K')
    s.regs = {'a': af >> 8, 'f': af & 255, 'bc': bc, 'de': de, 'hl': hl, '^a': af2 >> 8, '^f': af2 & 255, '^bc': bc2, '^de': de2,
              '^hl': hl2, 'ix': ix, 'iy': iy, 'sp': sp, 'pc': pc, 'i': d[27], 'r': d[26]}
    s.im = 0 if status & 8 else 2 if status & 2 else 1
    s.iff1, s.iff2, s.border = status & 1, status >> 2 & 1, d[34] & 7
    s.banks = {5: bytes(ram[:PAGE]), 2: bytes(ram[PAGE:2 * PAGE]), 0: bytes(ram[2 * PAGE:])}
    return s


class State:
    """A machine state built here (from an .sp, a snapshot inside a disk ...), written as a .z80 by z80()."""

    def __init__(self, machine):
        self.machine, self.regs, self.banks = machine, {}, {}
        self.im, self.iff1, self.iff2, self.border = 1, 0, 0, 7
        self.out7ffd, self.outfffd, self.ay = 0, 0, [0] * 16

    def z80(self):
        from skoolkit.snapshot import Z80
        blank = bytes(PAGE)
        if self.machine == '48K':
            ram = [b for k in (5, 2, 0) for b in self.banks.get(k, blank)]
        else:
            ram = [list(self.banks.get(k, blank)) for k in range(8)]
        z = Z80(ram=ram, machine=self.machine)
        state = ['im=%d' % self.im, 'iff=%d' % self.iff1, 'border=%d' % self.border, 'tstates=0']
        if self.machine != '48K':
            state += ['7ffd=%d' % self.out7ffd, 'fffd=%d' % self.outfffd] + ['ay[%d]=%d' % kv for kv in enumerate(self.ay)]
        z.set_registers_and_state(['%s=%d' % kv for kv in self.regs.items()], state)
        z.header[28] = self.iff2
        return bytes(z.data())


# ------------------------------------------------------------------------------------------- the machine a state was made on

def made_on(kind, d):
    """-> dict(machine, modelled, p7ffd, p1ffd (None: the file does not store it), note) of a snapshot's bytes."""
    p7, p1, note = 0, None, ''
    if len(d) < 87:
        raise FormatError('.%s: shorter than its header' % kind)
    if kind in ('z80', 'slt'):
        if _w(d, 6):
            name = '48K'
        else:
            v2 = _w(d, 30) == 23
            hid = d[34]
            name = (Z80_V2 if v2 else Z80_V3).get(hid, 'unknown machine %d' % hid)
            if d[37] & 0x80:
                name = {'48K': '16K', '128K': '+2', '+3': '+2A'}.get(name, name)
            p7 = d[35]
            p1 = d[86] if _w(d, 30) == 55 else None
    elif kind == 'szx':
        name = SZX_ID.get(d[6], 'unknown machine %d' % d[6])
        sp = szx_check(d)
        p7, p1 = sp[1], sp[2]                           # szx_check: at least four bytes
    elif kind == 'sna':
        name = '48K' if len(d) == SNA_SIZES[0] else '128K'
        if name == '128K' and len(d) < 49183:
            raise FormatError('.sna: cut short')
        if name == '128K':
            p7 = d[49181]
            if d[49182]:
                note = 'the TR-DOS ROM was paged in'
    else:
        name = '48K'
    return {'machine': name, 'modelled': name in MODELLED and not note, 'p7ffd': p7, 'p1ffd': p1, 'note': note}


def check_snapshot(kind, d):
    """Every page readable (FormatError if not), before SkoolKit reads the file."""
    if kind == 'z80':
        if z80_walk(d)['end'] != len(d):
            raise FormatError('.z80: %d bytes after its last page' % (len(d) - z80_walk(d)['end']))
    elif kind == 'slt':
        slt_split(d)
    elif kind == 'szx':
        szx_check(d)
    elif kind == 'sna' and len(d) not in SNA_SIZES:
        raise FormatError('.sna: %d bytes: not the size of a 48K or 128K snapshot (cut short?)' % len(d))
    elif kind == 'sp':
        sp_state(d)


def relabel(kind, d):
    """The same state named a 128K one: nothing but the machine's name and the 1FFD byte changes. The caller proves first that
    the state runs there (nexclash/foreign.py)."""
    b = bytearray(d)
    if kind in ('z80', 'slt'):
        if _w(d, 6):
            raise FormatError('a version 1 .z80 is a 48K state: nothing to relabel')
        have = set(z80_walk(d)['pages'])
        if not set(range(3, 11)) <= have:
            raise FormatError('.z80: memory page(s) %s missing for a 128K state' % sorted(set(range(3, 11)) - have))
        b[34] = 3 if _w(d, 30) == 23 else 4
        b[37] &= 0x7F
        if _w(d, 30) == 55:
            b[86] = 0
    elif kind == 'szx':
        b[6] = 2
        i = 8
        for bid, blk in szx_blocks(d):
            if bid == 'SPCR':
                b[i + 8 + 2] = 0
            i += 8 + len(blk)
    else:
        raise FormatError('%s: no machine name to change' % kind)
    return bytes(b)


# ------------------------------------------------------------------------------------------- .rzx

def rzx_walk(d):
    """[(block id, offset, length)] of an .rzx, bounds-checked."""
    if d[:4] != b'RZX!' or len(d) < 10:
        raise FormatError('.rzx: no header')
    out, i = [], 10
    while i < len(d):
        n = struct.unpack_from('<I', d, i + 1)[0] if i + 5 <= len(d) else 0
        if n >= 18 and i + n > len(d) and d[i] == 0x80:
            n = len(d) - i                              # the last play block is cut short: what is there still plays
        if n < 5 or i + n > len(d):
            raise FormatError('.rzx: damaged or cut short at byte %d' % i)
        out.append((d[i], i, n))
        i += n
    return out


def rzx_snapshots(d):
    """[(kind, state bytes, offset, length)] of the snapshots inside a recording."""
    out = []
    for t, i, n in rzx_walk(d):
        if t != 0x30:
            continue
        if n < 17:
            raise FormatError('.rzx: a snapshot block is cut short')
        flags = struct.unpack_from('<I', d, i + 5)[0]
        ext = d[i + 9:i + 13].split(b'\0')[0].decode('latin-1').lower()
        body = d[i + 17:i + n]
        if flags & 1:
            raise FormatError('.rzx: its start state is a separate file, not in the recording')
        if flags & 2:
            body = inflate(body, 4 << 20, '.rzx start state')
        kind = 'szx' if body[:4] == b'ZXST' else ext
        if kind not in SNAPSHOTS:
            raise FormatError('.rzx: its start state is of an unknown type (%s)' % (ext or '?'))
        out.append((kind, body, i, n))
    return out


def relabel_rzx(d):
    """The recording with every state inside it relabelled to 128K; the recorded play is untouched."""
    out, at = bytearray(), 0
    for kind, body, i, n in rzx_snapshots(d):
        new = body if made_on(kind, body)['modelled'] else relabel(kind, body)
        z = zlib.compress(new, 9)
        out += d[at:i] + b'\x30' + struct.pack('<II', 17 + len(z), 2) + kind.encode()[:3].ljust(4, b'\0') + struct.pack('<I', len(new)) + z
        at = i + n
    return bytes(out + d[at:])


# ------------------------------------------------------------------------------------------- containers

def members(kind, d, name=''):
    """The files inside a container: [(name, bytes)], unpacked in memory within the limits."""
    if kind == 'gz':
        if len(d) < 18:
            raise FormatError('.gz: cut short')
        o = zlib.decompressobj(31)
        try:
            out = o.decompress(d, MAX_MEMBER + 1)
        except zlib.error as e:
            raise FormatError('.gz: damaged (%s)' % e)
        if len(out) > MAX_MEMBER:
            raise FormatError('.gz: unpacks to more than %d bytes' % MAX_MEMBER)
        if not o.eof:
            raise FormatError('.gz: cut short')
        base = os.path.basename(name)
        return [(base[:-3] if base.lower().endswith('.gz') else base or 'member', out)]
    try:
        z = zipfile.ZipFile(io.BytesIO(d))
        infos = [i for i in z.infolist() if not i.is_dir()]
        if len(infos) > MAX_MEMBERS:
            raise FormatError('.zip: %d files in it (limit %d)' % (len(infos), MAX_MEMBERS))
        out, total = [], 0
        for i in infos:
            if i.flag_bits & ENC_BITS:
                raise FormatError('.zip: %s is encrypted' % i.filename)
            with z.open(i) as f:                        # the size in the zip is a claim: read against the limit
                b = f.read(MAX_MEMBER + 1)
            total += len(b)
            if len(b) > MAX_MEMBER or total > 4 * MAX_MEMBER:
                raise FormatError('.zip: unpacks to more than the limit (%s)' % i.filename)
            out.append((i.filename, b))
        return out
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, OSError, zlib.error, struct.error) as e:
        raise FormatError('.zip: cannot be unpacked (%s)' % e)


# ------------------------------------------------------------------------------------------- identify

def _xor(b):
    x = 0
    for v in b:
        x ^= v
    return x


def tap_blocks(d):
    """[block bytes] of a .tap; FormatError when a block runs past the end."""
    out, i = [], 0
    while i < len(d):
        if i + 2 > len(d) or i + 2 + _w(d, i) > len(d):
            raise FormatError('.tap: cut short in block %d' % (len(out) + 1))
        out.append(d[i + 2:i + 2 + _w(d, i)])
        i += 2 + _w(d, i)
    return out


def hobeta_ok(d):
    """The 17-byte Hobeta header's own checksum."""
    return len(d) >= 17 and sum(b * 257 + k for k, b in enumerate(d[:15])) & 0xFFFF == _w(d, 15) and any(d[:8])


def mdr_ok(d):
    """Sectors of 543 bytes whose headers carry the right checksum (a cartridge file: 254 of them and a write-protect byte)."""
    if len(d) < 543 or len(d) % 543 not in (0, 1):
        return False
    good = sum(1 for i in range(0, len(d) - 542, 543) if d[i] & 1 and sum(d[i:i + 14]) % 255 == d[i + 14])
    return good >= 0.5 * (len(d) // 543)


def trd_ok(d):
    """The TR-DOS mark in the disk's ninth sector."""
    return len(d) >= 0x900 and len(d) % 256 == 0 and d[0x8E7] == 0x10 and d[0x8E3] in (0x16, 0x17, 0x18, 0x19)


def mgt_ok(d):
    """An 800K / 400K image whose directory entries are all plausible +D ones."""
    if len(d) not in (819200, 409600):
        return False
    used = 0
    for i in range(20):
        e = d[i * 256:i * 256 + 256]
        if e[0] & 0x3F:
            if e[0] & 0x3F > 12 or not 1 <= e[14] <= 10 or e[13] & 0x7F > 79 or not any(e[1:11]):
                return False
            used += 1
    return used > 0


def opd_ok(d):
    """An Opus Discovery image: its boot sector names the geometry (tracks, sectors) the file's size has."""
    return len(d) in (184320, 368640, 737280) and d[0] == 0x18 and d[2] in (40, 80) and d[3] == 18


MAGIC = ((b'RZX!', 'rzx'), (b'ZXTape!\x1a', 'tzx'), (b'PZXT', 'pzx'), (b'Compressed Square Wave\x1a', 'csw'), (b'ZXST', 'szx'),
         (b'PK\x03\x04', 'zip'), (b'\x1f\x8b', 'gz'), (b'SINCLAIR', 'scl'), (b'FDI', 'fdi'), (b'UDI!', 'udi'), (b'udi!', 'udi'),
         (b'MV - CPC', 'dsk'), (b'EXTENDED CPC DSK', 'dsk'))


def identify(d, name=''):
    """-> the kind (a key of WHAT) by the file's content; FormatError when nothing fits. `name` only words the refusal and
    decides between a tape and a snapshot for a damaged file, so that its own reader can say what is wrong."""
    for m, k in MAGIC:
        if d[:len(m)] == m:
            return k
    if d[:4] == b'RIFF' and d[8:12] == b'WAVE':
        return 'wav'
    if d[:2] == b'SP' and len(d) >= 38 and len(d) == 38 + _w(d, 2):
        return 'sp'
    if len(d) in SNA_SIZES:
        return 'sna'
    for ok, k in ((trd_ok, 'trd'), (hobeta_ok, 'hobeta'), (mdr_ok, 'mdr'), (mgt_ok, 'mgt'), (opd_ok, 'opd')):
        if ok(d):
            return k
    try:
        blocks = tap_blocks(d)
        if blocks and any(len(b) > 1 and not _xor(b) for b in blocks):
            return 'tap'
    except FormatError:
        pass
    try:
        return 'z80' if z80_walk(d)['end'] == len(d) else 'slt'
    except FormatError:
        pass
    ext = os.path.splitext(name)[1].lower()[1:]
    if ext in ('z80', 'slt', 'sna', 'tap'):             # named so but damaged: its reader gives the reason
        return ext
    raise FormatError('%s is not a Spectrum file this toolkit knows (%d bytes, no known signature)' % (os.path.basename(name) or 'the file', len(d)))


def advice(path):
    """-> one line when a command that takes a snapshot is given something else, or a snapshot under another type's extension;
    None when SkoolKit reads the file as it is (or it is damaged or missing: the command's own message says so)."""
    name, ext = os.path.basename(path), os.path.splitext(path)[1].lower()[1:]
    try:
        kind = identify(read_file(path), path)
    except FormatError as e:
        return None if ext in NATIVE or not os.path.isfile(path) else 'not a snapshot: %s' % e
    if kind == ext and kind in NATIVE:
        return None
    if kind in TAPES + ('wav',):
        return None if kind == 'wav' and ext in NATIVE else TAPE_LINE % (name, WHAT[kind])
    return '%s is %s%s. %s' % (name, WHAT[kind], '' if kind not in NATIVE else ', not what its name says', LOAD_LINE)


def describe(path):
    """-> [lines] for the command."""
    d = read_file(path)
    k = identify(d, path)
    out = ['%s: %s, %d bytes' % (os.path.basename(path), WHAT[k], len(d))]
    if k in CONTAINERS:
        for n, b in members(k, d, path):
            try:
                out.append('  %s: %s' % (n, WHAT[identify(b, n)]))
            except FormatError:
                out.append('  %s: not a Spectrum file' % n)
    states = [(k, d)] if k in SNAPSHOTS else [x[:2] for x in rzx_snapshots(d)] if k == 'rzx' else []
    for sk, sd in states[:1]:
        check_snapshot(sk, sd)
        m = made_on(sk, sd)
        out.append('  made on: %s%s%s' % (m['machine'], '' if m['modelled'] else ' (not simulated here)', ', ' + m['note'] if m['note'] else ''))
    if k == 'slt':
        _, lev, other = slt_split(d)
        out.append('  %d level(s) behind the snapshot, %d other part(s)' % (len(lev), len(other)))
    return out


# ------------------------------------------------------------------------------------------- self check (made-up files)

def made_z80(code=b'\x18\xfe', hw=None, p7ffd=0x10, p1ffd=None, pc=0x8000):
    """A made-up .z80: version 1 48K (hw None), else version 3 with 8 pages and that hardware id."""
    if hw is None:
        h = bytearray(30)
        h[6:8] = pc.to_bytes(2, 'little')
        h[8:10] = (0xFF00).to_bytes(2, 'little')
        ram = bytearray(3 * PAGE)
        ram[PAGE:PAGE + len(code)] = code
        return bytes(h + ram)
    n = 55 if p1ffd is not None else 54
    h = bytearray(32 + n)
    h[8:10], h[30:32], h[32:34] = (0xBF00).to_bytes(2, 'little'), n.to_bytes(2, 'little'), pc.to_bytes(2, 'little')
    h[34], h[35], h[29] = hw, p7ffd, 1
    if p1ffd is not None:
        h[86] = p1ffd
    out = bytes(h)
    for page in range(3, 11):
        out += b'\xff\xff' + bytes([page]) + (code if page == 5 else b'').ljust(PAGE, b'\0')
    return out


def refuses(f, *a):
    """The FormatError text of f(*a), or None when it did not refuse; any other exception is a failure of the reader."""
    try:
        f(*a)
    except FormatError as e:
        return str(e)
    except Exception as e:                              # noqa: BLE001 - the point of the check
        return 'CRASH %s: %s' % (type(e).__name__, e)
    return None


def _whole(d):
    """Every reader a file of this kind goes through."""
    k = identify(d, 'x.z80')
    if k == 'rzx':
        relabel_rzx(d)
    elif k in SNAPSHOTS:
        made_on(k, d)
        check_snapshot(k, d)


def selfcheck():
    """Made-up files, both ways: each type is named by content whatever its extension, a good one reads, a cut or altered one is
    refused in words (never a crash, never a wrong state). -> failures"""
    bad = []
    z1, z3 = made_z80(), made_z80(hw=4)
    slt = z3 + b'\0\0\0SLT' + struct.pack('<HHI', 1, 0, 5) + b'\0\0' + b'level'
    sp = b'SP' + struct.pack('<HH', 0xC000, 0x4000) + struct.pack('<16H', *([0x1111] * 11 + [0xFF00, 0x8000, 0, 2, 3]))      # EI, IM 2
    sp += bytes(PAGE) + b'\x18\xfe' + bytes(2 * PAGE - 2)
    page = zlib.compress(bytes(PAGE))
    szx = b'ZXST\x01\x04\x02\x00' + b''.join(b'RAMP' + struct.pack('<IHB', 3 + len(page), 1, k) + page for k in range(8)) + \
        b'SPCR' + struct.pack('<I', 8) + bytes([7, 0x10, 0, 7, 0, 0, 0, 0]) + b'Z80R' + struct.pack('<I', 37) + bytes(37)
    tap = b'\x04\x00\x00\x01\x02\x03'
    hob = bytearray(b'boot    B' + struct.pack('<HHBB', 10, 10, 0, 1))
    hob += struct.pack('<H', sum(b * 257 + k for k, b in enumerate(hob)) & 0xFFFF) + bytes(256)
    good = {'z80': z1, 'slt': slt, 'sp': sp, 'szx': szx, 'tap': tap, 'hobeta': bytes(hob), 'sna': bytes(49179)}
    for k, d in good.items():
        got = identify(d, 'x.bin')
        if got != k:
            bad.append('%s named %s' % (k, got))
        if k in SNAPSHOTS and refuses(check_snapshot, k, d):
            bad.append('%s: a good file refused: %s' % (k, refuses(check_snapshot, k, d)))
    if identify(z3) != 'z80' or made_on('z80', z3)['machine'] != '128K' or made_on('szx', szx)['machine'] != '128K':
        bad.append('128K snapshots not named so')
    s = sp_state(sp)
    if (s.regs['pc'], s.regs['sp'], s.im, s.iff1, s.banks[2][:2]) != (0x8000, 0xFF00, 2, 1, b'\x18\xfe'):
        bad.append('.sp state: %s im %d' % (s.regs, s.im))
    else:
        from skoolkit.snapshot import Snapshot
        t = Snapshot.get(s.z80(), 'z80')
        if (t.pc, t.sp, t.im, t.iff1, t.iff2, t.bc, t.machine) != (0x8000, 0xFF00, 2, 1, 0, 0x1111, '48K') or t.ram(-1)[PAGE:PAGE + 2] != [0x18, 0xFE]:
            bad.append('.sp as .z80: %s' % [t.pc, t.sp, t.im, t.iff1, t.iff2, t.bc])
    if slt_split(slt)[0] != z3 or slt_split(slt)[1] != {0: 5}:
        bad.append('.slt parts: %s' % (slt_split(slt)[1:],))
    pent = made_z80(hw=9)
    p3 = made_z80(hw=7, p1ffd=4)
    if made_on('z80', pent)['modelled'] or made_on('z80', p3)['p1ffd'] != 4 or not made_on('z80', relabel('z80', p3))['modelled']:
        bad.append('machine names: %s %s' % (made_on('z80', pent), made_on('z80', p3)))
    rzx = b'RZX!\0\x0d\0\0\0\0' + b'\x30' + struct.pack('<II', 17 + len(p3), 0) + b'z80\0' + struct.pack('<I', len(p3)) + p3 + \
        b'\x80' + struct.pack('<IIBII', 18 + 4, 1, 0, 0, 0) + b'\x01\0\0\0'
    r = relabel_rzx(rzx)
    if made_on(*rzx_snapshots(r)[0][:2])['machine'] != '128K' or r[-22:] != rzx[-22:]:
        bad.append('.rzx relabel')
    # damaged files: refused in words
    cut = {'z80': (check_snapshot, 'z80', z3[:-100]), 'z80 extra': (check_snapshot, 'z80', z3 + b'\0\0\0junk'), 'z80 v1': (check_snapshot, 'z80', z1[:-1]),
           'slt': (slt_split, slt[:-60]), 'slt no levels': (slt_split, slt[:len(z3) + 9]), 'szx': (check_snapshot, 'szx', szx[:-30]),
           'szx page': (check_snapshot, 'szx', szx.replace(page, zlib.compress(bytes(PAGE - 1)))), 'sna': (check_snapshot, 'sna', bytes(49178)),
           'sp': (sp_state, sp[:-1]), 'rzx': (rzx_walk, rzx[:-30]), 'tap': (tap_blocks, tap[:-1]), 'unknown': (identify, b'hello world', 'x.xyz'),
           'bomb': (inflate, zlib.compress(bytes(1 << 20)), PAGE, 'x'), 'gz': (members, 'gz', b'\x1f\x8b\x08' + bytes(30))}
    for k, a in cut.items():
        why = refuses(*a)
        if not why or why.startswith('CRASH'):
            bad.append('damaged %s: %s' % (k, why))
    for k, d in dict(good, rzx=rzx, v3=z3).items():     # cut anywhere, or a byte changed: read or refused, never a crash
        for n in list(range(0, min(len(d), 140))) + list(range(140, len(d), max(1, len(d) // 25))):
            for x in (d[:n], d[:n] + bytes([d[n] ^ 0xFF]) + d[n + 1:]):
                why = refuses(_whole, x)
                if why and why.startswith('CRASH'):
                    bad.append('%s damaged at %d: %s' % (k, n, why))
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('a/GAME.Z80', z1)
        z.writestr('readme.txt', 'x')
    zz = b.getvalue()
    if [n for n, _ in members('zip', zz)] != ['a/GAME.Z80', 'readme.txt'] or members('zip', zz)[0][1] != z1 or identify(zz) != 'zip':
        bad.append('zip members')
    for k in range(0, len(zz), max(1, len(zz) // 40)):  # a zip cut anywhere
        why = refuses(members, 'zip', zz[:k])
        if not why or why.startswith('CRASH'):
            bad.append('zip cut at %d: %s' % (k, why))
    return bad


def main(argv=None):
    a = sys.argv[1:] if argv is None else argv
    if len(a) != 1 or a[0].startswith('-'):
        print('usage: python -m nexclash.formats FILE')
        return 2
    try:
        print('\n'.join(describe(a[0])))
    except FormatError as e:
        print('formats: %s' % e)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
