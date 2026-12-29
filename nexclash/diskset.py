"""Disk inputs: a game whose build reads its own TR-DOS disk (.trd, .scl) beside the start state, as nexclash/tapeset.py is for tapes.

- Which disk it is, is decided by CONTENT: the sectors the build uses (`parts`: first sector from the disk's start, count) and the MD5 of
  their bytes. Never the file's name, and not the file's MD5: a played disk holds saved games, a copy may be cut or padded.
- The engine lists what it takes in its sites table, docs/sites/<engine>.json: "disks": [{"name", "parts", "md5", "start"}]. "start" is
  for `python nexclash.py auto FILE.trd` (nexclash/diskboot.py prepare): the keys and the address at which the disk's own loader has the
  game ready. With a start state of your own: `auto GAME.z80 --disk FILE.trd`.
- A record carries a disk as it carries tapes: a file of an `inputs.tapes` set (MD5 of the whole file there: it names one stored file).
- `reader` is the disk answered from memory: the bytes that go in the place of a game's own sector routine, whichever way it reached the
  disk (CALL 0x3D13 with C = 5, or its own code through JP 0x3D2F: `sector_code` finds both). Saves belong on the card: sdsave.EngineTape
  through sdengine.install (tape=False: no tape behind it) or, for a program that saves by file name, sdsave.trdos_sites. A disk too big for the
  memory, or saves written sector by sector: nexclash/diskcard.py answers both from the card.

    python -m nexclash.diskset FILE [FIRST-COUNT ...]     what a sites table needs of a disk (no parts given: all its files)
"""
import hashlib
import json
import os
import re
import sys

SIZE, A_TRACK, DATA_FROM = 256, 16, 16
KINDS = ('.trd', '.scl')
SCL = b'SINCLAIR'


def is_disk(path):
    return os.path.splitext(str(path))[1].lower() in KINDS


def sectors(data):
    """{sector number from the disk's start: 256 bytes} of a .trd (as it lies) or an .scl (its files one after another from track 1, as they
    are copied to a disk). ValueError: neither, or cut short."""
    if data[:8] != SCL:
        if len(data) < 9 * SIZE or len(data) % SIZE or data[8 * SIZE + 0xE7] != 0x10:
            raise ValueError('not a TR-DOS disk image (.trd or .scl)')
        return {k: data[k * SIZE:(k + 1) * SIZE] for k in range(len(data) // SIZE)}
    n, out, cat, first = data[8] if len(data) > 8 else 0, {}, b'', DATA_FROM
    at = 9 + 14 * n                                             # not-address: 14 bytes a catalogue entry
    for i in range(n):
        e = data[9 + 14 * i:23 + 14 * i]                        # not-address: the same
        if len(e) < 14 or at + SIZE * e[13] > len(data):        # not-address: the same
            raise ValueError('the .scl file is cut short')
        cat += e + bytes((first % A_TRACK, first // A_TRACK))
        for k in range(e[13]):                                  # not-address: the entry's count of sectors
            out[first + k] = data[at + SIZE * k:at + SIZE * (k + 1)]
        first, at = first + e[13], at + SIZE * e[13]            # not-address: the same
    out.update({k: cat.ljust(8 * SIZE, b'\0')[k * SIZE:(k + 1) * SIZE] for k in range(8)})
    return out


class Disk:
    """One image: .path, .sectors; part(first, count) -> bytes, or ValueError when the file does not hold them all"""

    def __init__(self, path, data=None):
        self.path = path
        if data is None:
            with open(path, 'rb') as f:
                data = f.read()
        try:
            self.sectors = sectors(data)
        except ValueError as e:
            raise ValueError('%s: %s' % (os.path.basename(path), e))

    def part(self, first, count):
        got = [self.sectors.get(k) for k in range(first, first + count)]
        if None in got:
            raise ValueError('%s does not hold sector %d' % (os.path.basename(self.path), first + got.index(None)))
        return b''.join(got)

    def digest(self, parts):
        """MD5 over the sectors of the parts, in order; None when one is not there"""
        try:
            return hashlib.md5(b''.join(self.part(*p) for p in parts)).hexdigest()
        except ValueError:
            return None

    def files(self):
        """[(name, type, first sector, count)] of the catalogue, deleted files left out"""
        out = []
        for i in range(128):                                    # not-address: entries of a catalogue
            e = self.sectors.get(i // 16, bytes(SIZE))[i % 16 * 16:i % 16 * 16 + 16]
            if not e[0]:
                break
            if e[0] != 1 and e[13]:                             # not-address: the entry's count of sectors
                out.append((e[:8].decode('latin-1').rstrip(), chr(e[8]), e[15] * A_TRACK + e[14], e[13]))     # not-address: the same
        return out


def match(disk, accepted):
    """The entry of `accepted` (a sites table's "disks") this disk is, by its sectors; ValueError naming what is wanted."""
    for want in accepted:
        if disk.digest(want['parts']) == want['md5']:
            return want
    raise ValueError('%s is not a disk this build knows. It wants: %s. This disk holds: %s' % (
        os.path.basename(disk.path), '; '.join('%s (sectors %s)' % (w['name'], ', '.join('%d-%d' % (a, a + n - 1) for a, n in w['parts']))
                                              for w in accepted) or 'nothing', ', '.join(sorted({f[0] for f in disk.files()})) or 'no files'))


def load(paths, accepted):
    """The game's one disk (a.disk of `auto`) -> (Disk, its entry). ValueError: none given, not there, or not one the build knows."""
    if not paths:
        raise ValueError('this game builds from its disk: give it with --disk (%s)' % '; '.join(w['name'] for w in accepted))
    if len(paths) != 1:
        raise ValueError('one disk is wanted, %d are given' % len(paths))
    if not os.path.isfile(paths[0]):
        raise ValueError('disk %s not found' % paths[0])
    d = Disk(paths[0])
    return d, match(d, accepted)


def tables(root=None):
    """{engine: its "disks"} of every sites table that lists some"""
    root = root or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'sites')
    out = {}
    for n in sorted(os.listdir(root)):
        if n.endswith('.json'):
            with open(os.path.join(root, n), encoding='utf-8') as f:
                text = f.read()
            if '"disks"' in text:
                t = json.loads(text).get('disks')
                if t:
                    out[n[:-5]] = t                             # not-address: without .json
    return out


def engine_of(disk, known=None):
    """-> (engine, its entry) for this disk; ValueError with the disk's files when no engine or more than one lists it"""
    known = tables() if known is None else known
    hits = [(n, w) for n, t in known.items() for w in t if disk.digest(w['parts']) == w['md5']]
    if len({n for n, _w in hits}) == 1:
        return hits[0]
    raise ValueError('%s: %s. It holds: %s. A game on a disk without an engine: make a start state first (python nexclash.py load)' % (
        os.path.basename(disk.path), 'more than one engine builds from this disk' if hits else 'no engine builds from this disk',
        ', '.join(sorted({f[0] for f in disk.files()})) or 'no files'))


def table_problems(disks):
    """What is wrong with a "disks" list -> [text]"""
    bad = []
    for w in disks:
        parts = w.get('parts') or []
        if not w.get('name') or not re.fullmatch('[0-9a-f]{32}', str(w.get('md5'))):
            bad.append('a disk needs a name and the md5 of its parts: %s' % str(w)[:80])
        if not parts or any(len(p) != 2 or p[0] < 0 or p[1] < 1 for p in parts):
            bad.append('a disk needs parts [[first sector, count], ...]: %s' % w.get('name'))
        elif any(a <= 8 < a + n for a, n in parts):
            bad.append('sector 8 of a disk holds its free space, which every save changes: %s' % w.get('name'))
        s = w.get('start')
        if s is not None and not (s.get('pc') and s.get('machine') in ('48', '128')):
            bad.append('a disk\'s start needs machine (48 or 128) and pc: %s' % w.get('name'))
    return bad


def check_record(rec):
    """nexclash/tapeset.py check_record for a record whose sets hold disks as well: a disk set is the
    game's disks in their order (one, or two for a game on two), each with name, md5 and path"""
    from . import tapeset
    sets = rec.get('inputs', {}).get('tapes', [])
    disks = [s for s in sets if any(is_disk(f.get('name', '')) for f in s.get('files') or [])]
    bad = tapeset.check_record(dict(rec, inputs=dict(rec.get('inputs', {}), tapes=[s for s in sets if s not in disks])))
    for s in disks:
        if not s.get('set') or any(not is_disk(f.get('name', '')) or not f.get('path') or not re.fullmatch('[0-9a-f]{32}', str(f.get('md5')))
                                   for f in s['files']):
            bad.append('disk set %s: disks only, each with a name, md5 and path' % s.get('set'))
    held = [f.get('md5') for s in disks for f in s['files']]
    if len(set(held)) < len(held):
        bad.append('the same disk stands twice in the disk sets')
    return bad


def arguments(paths):
    """auto's options for the files of a record's set: --disk for a disk, --tape for the rest"""
    return [a for p in paths for a in ('--disk' if is_disk(p) else '--tape', p)]


# ---- the disk answered from memory
def reader(first, count, page, slot=1, back=0xFF, trdos=False):
    """Position-independent code in the place of a game's sector routine: B sectors (0 = 256) from logical track D, sector E (1-16; trdos:
    0-15 and the place behind the last one left at 0x5CF4, as function 5 of 0x3D13 does) to HL up, out of `count` sectors from `first` that
    lie in the Next pages from `page`. The pages come in at MMU slot `slot`, `back` goes there afterwards.
    -> A = 0, Z, no carry, B = 0, HL behind the last byte, DE kept. A sector that is not kept: carry, A = 1, nothing more is written.
    Off by this routine: interrupts (as with a disk). The stack must not lie in the window."""
    w = lambda v: (v & 0xFFFF).to_bytes(2, 'little')
    c = b'\xF3\xD5\xE5\x7B\x6A\x26\x00\x29\x29\x29\x29\x11' + w(-first - (0 if trdos else 1)) + b'\x19\x85\x6F\x30\x01\x24'
    # DI, PUSH DE, HL; HL = D * 16 - first (- 1); + A = E with its carry
    top = len(c)
    c += b'\xE5\x11' + w(-count) + b'\x19\xE1'                                  # carry: not among those kept (one before them too)
    c += b'\x38\0'
    out = len(c)
    c += b'\x7D\xE6\x1F\xC6' + bytes([slot * 0x20]) + b'\x57\x1E\x00\xE5\x29\x29\x29\x7C\xC6' + bytes([page])
    c += b'\xED\x92' + bytes([0x50 + slot]) + b'\xE1\x23\xE3\xEB\xC5\x01\x00\x01\xED\xB0\xC1\xEB\xE3'
    c += b'\x10' + bytes([top - len(c) - 2 & 0xFF])
    if trdos:
        c += b'\x11' + w(first) + b'\x19\x7D\xE6\x0F\x5F\x29\x29\x29\x29\x54\xED\x53\xF4\x5C'
    c += b'\xAF\x18\x03'                                                        # read: over the next two
    c = c[:out - 1] + bytes([len(c) - out]) + c[out:]
    return c + b'\x3E\x01\x37' + b'\xED\x91' + bytes([0x50 + slot, back]) + b'\xE1\xD1\xC9'


CALLS = {0x3D13: 'TR-DOS', 0x3D2E: 'own', 0x3D2F: 'own'}
WAIT = 8                                                        # not-address: bytes looked back for the function's number


def sector_code(ram):
    """How a program in this 64K view reads or writes the disk's sectors: [(address, 'TR-DOS', function 5 or 6)] for each CALL / JP 0x3D13
    with LD C,5 / 6 before it, [(address, 'own', the disk ROM's routines it names)] for each JP / CALL 0x3D2F (or 0x3D2E, the byte before). Its own code counts only when
    it names a routine nexclash/betadisk.py knows (LD IX / HL / DE / BC,nn), so stray bytes are not a find."""
    from .betadisk import ROUTINES
    out = []
    for m in re.finditer(rb'[\xCD\xC3]([\x13\x2E\x2F])\x3D', ram[0x4000:], re.S):
        at = 0x4000 + m.start()
        if m[1] == b'\x13':
            k = ram.rfind(b'\x0E', at - WAIT, at)
            if k >= 0 and k + 1 < at and ram[k + 1] in (5, 6):
                out.append((at, 'TR-DOS', ram[k + 1]))
            continue
        near = ram[max(0x4000, at - 512):at + 512]              # not-address: bytes round it
        found = {int.from_bytes(x[1], 'little') for x in re.finditer(rb'(?=[\x21\x11\x01](..))', near, re.S)} & set(ROUTINES)
        if found:
            out.append((at, 'own', tuple(sorted(found))))
    return out


def made_trd(spots, files=()):
    """A made-up .trd: {sector number: bytes}, files [(name, type, first, count)]"""
    d = bytearray(160 * A_TRACK * SIZE)                         # not-address: tracks of a disk
    for i, (name, t, first, n) in enumerate(files):
        d[16 * i:16 * i + 16] = name.encode().ljust(8) + t.encode() + bytes((0, 0, 0, n, n, first % 16, first // 16))
    d[8 * SIZE + 0xE7] = 0x10
    for k, v in spots.items():
        d[k * SIZE:(k + 1) * SIZE] = v.ljust(SIZE, b'\0')
    return bytes(d)


def selfcheck():
    """Made-up disks (no game's bytes): the same sectors in a .trd, a cut .trd and an .scl are the same disk; a saved game on it changes
    nothing; one other byte, a missing sector, a tape and a second disk are refused with what is wanted. The code from memory gives what a
    reader of its own (nexclash/betadisk.py) and function 5 give, over a side, a track and a page; a sector outside is an error. -> failures"""
    import tempfile
    from skoolkit.simulator import Simulator
    from . import betadisk as B, z80n
    bad = []

    def ck(ok, what):
        if not ok:
            bad.append(what)
    first, count = 21, 70                                       # not-address: two and a bit 8K pages of sectors
    body = {k: bytes((k * 11 + i * 5 + i // 7) & 255 for i in range(SIZE)) for k in range(16, 100)}
    trd = made_trd(body, [('game', 'C', 16, 84)])
    scl = SCL + b'\x01' + b'game    C' + bytes((0, 0, 0, 84, 84)) + b''.join(body[k] for k in sorted(body))
    want = {'name': 'the made-up disk', 'parts': [[first, count]], 'md5': hashlib.md5(b''.join(body[k] for k in range(first, first + count))).hexdigest(),
            'start': {'machine': '48', 'pc': '0x8000'}}
    ck(not table_problems([want]), 'a right table refused')
    for wrong in (dict(want, parts=[[0, 20]]), dict(want, md5='x'), dict(want, parts=[]), dict(want, start={'pc': '0x8000'})):
        ck(table_problems([wrong]), 'a wrong table accepted: %s' % wrong)
    played = bytearray(trd)
    played[10 * SIZE:12 * SIZE] = b'\x55' * (2 * SIZE)
    other = bytearray(trd)
    other[(first + count) * SIZE - 1] ^= 1
    with tempfile.TemporaryDirectory() as tmp:
        def put(name, data):
            p = os.path.join(tmp, name)
            with open(p, 'wb') as f:
                f.write(data)
            return p
        for name, data in (('a.trd', trd), ('cut.trd', trd[:100 * SIZE]), ('b.scl', scl), ('played.trd', bytes(played))):
            try:
                d, w = load([put(name, data)], [dict(want, md5='0' * 32), want])
                ck(w is want and engine_of(d, {'zed': [want]}) == ('zed', want), '%s: not the right entry' % name)
            except ValueError as e:
                bad.append('%s refused: %s' % (name, e))
        for what, paths, text in (('another byte', [put('x.trd', bytes(other))], 'the made-up disk (sectors 21-90)'),
                                  ('a missing sector', [put('y.trd', trd[:90 * SIZE])], 'not a disk this build knows'),
                                  ('a cut .scl', [put('z.scl', scl[:-SIZE])], 'cut short'), ('a tape', [put('t.trd', b'\x13\0' * 400)], 'not a TR-DOS disk'),
                                  ('two disks', [put('1.trd', trd)] * 2, 'one disk'), ('no disk', [], '--disk'), ('no file', ['nowhere.trd'], 'not found')):
            try:
                load(paths, [want])
                bad.append('%s was accepted' % what)
            except ValueError as e:
                ck(text in str(e), '%s: the message is %s' % (what, e))
        for known, text in (({}, 'no engine'), ({'zed': [want], 'zod': [want]}, 'more than one')):
            try:
                engine_of(Disk(put('2.trd', trd)), known)
                bad.append('an engine for %s' % text)
            except ValueError as e:
                ck(text in str(e) and 'game' in str(e), 'engine_of: %s' % e)
    one = {'set': 'disk', 'files': [{'name': 'a.trd', 'md5': '1' * 32, 'path': 'a/a.trd'}]}
    rec = lambda *t: {'inputs': {'tapes': list(t)}}
    ck(not check_record(rec(one)) and not check_record(rec()), 'a right disk set refused')
    for wrong in (rec(one, dict(one, set='b')), rec(dict(one, files=one['files'] * 2)), rec({'set': 'x', 'files': [{'name': 'b.trd', 'path': 'b'}]})):
        ck(check_record(wrong), 'a wrong disk set accepted: %s' % wrong)
    ck(arguments(['a.TRD', 'b.tap']) == ['--disk', 'a.TRD', '--tape', 'b.tap'], 'arguments')
    # the answer from memory beside the disk
    kept = b''.join(body[k] for k in range(first, first + count))
    own = B.made_reader(0x8000)[0]

    def both(d, e, b, trdos=False, wreck=None):
        """-> (memory and registers of the build's code, of the disk's reader)"""
        res = []
        for build in (1, 0):
            mem = [0] * 65536
            code = reader(first, count, 40, trdos=trdos) if build else own
            mem[0x8000:0x8000 + len(code)] = code
            s = Simulator(mem)
            r, pages = s.registers, []

            def nextreg(reg, v):
                pages.append((reg, v))
                if v != 0xFF:
                    k = (v - 40) * 0x2000
                    s.memory[0x2000:0x4000] = list(kept[k:k + 0x2000].ljust(0x2000, b'\x77'))
            z80n.install(s, nextreg)
            r[B.SP] = 0x7F00
            r[B.B], r[B.D], r[B.E], r[B.H], r[B.L] = b, d, e + (trdos and not build), 0x90, 0x00
            B.run(s, 0x8000, B.Drive(dict(body)))
            if build:
                ck(pages[-1] == (0x51, 0xFF), 'the window is not put back')
            res.append((bytes(s.memory[0x9000:0xF000]), r[B.A], r[B.F] & 0x41, r[B.B], r[B.H] << 8 | r[B.L], bytes(s.memory[0x5CF4:0x5CF6])))
        return res
    for d, e, b in ((1, 6, 1), (1, 15, 5), (2, 16, 40), (5, 11, 1)):
        x, y = both(d, e, b)
        ck(x[:5] == y[:5] and x[1] == 0, 'track %d sector %d, %d sectors: %s, %s' % (d, e, b, x[1:], y[1:]))
        x, y = both(d, e - 1, b, trdos=True)
        n = d * 16 + e - 1 + b
        ck(x[:5] == y[:5] and x[5] == bytes((n % 16, n // 16)), 'function 5: track %d sector %d: %s' % (d, e - 1, x[1:]))
    for d, e, b, n in ((1, 5, 1, 0), (5, 12, 1, 0), (5, 10, 3, 2)):
        x, y = both(d, e, b)
        ck(x[1] == 1 and x[2] & 1 and x[0][n * SIZE:] == bytes(len(x[0]) - n * SIZE), 'a sector outside those kept: %s' % (x[1:],))
    ram = bytearray(65536)
    ram[0x8000:0x8000 + len(own)] = own
    ram[0x9000:0x9008] = b'\x0E\x05\x06\x01\xCD\x13\x3D\xC9'
    ram[0xA000:0xA003] = b'\xC3\x2F\x3D'
    ram[0xB000:0xB005] = b'\x0E\x0A\xCD\x13\x3D'
    got = sector_code(bytes(ram).replace(own[-3:], b'\xC3\x2E\x3D'))
    ck([g[:2] for g in got] == [(0x8000 + len(own) - 3, 'own'), (0x9004, 'TR-DOS')], 'sector_code, 0x3D2E: %s' % got)
    got = sector_code(bytes(ram))
    ck([g[:2] for g in got] == [(0x8000 + len(own) - 3, 'own'), (0x9004, 'TR-DOS')] and len(got[0][2]) == 6, 'sector_code: %s' % got)
    one, two = ({'name': 'made_%d.trd' % n, 'md5': '%032x' % n, 'path': 'made/made_%d.trd' % n} for n in (1, 2))
    rec = lambda *sets: {'id': 'made', 'inputs': {'tapes': [{'set': 's%d' % n, 'files': list(f)} for n, f in enumerate(sets)]}}
    for want, r in ((0, rec([one])), (0, rec([one, two])), (0, rec([one], [two])), (1, rec([one, one])), (1, rec([one], [one])),
                    (1, rec([one, dict(two, md5='')])), (1, rec([one, dict(two, path='')])), (1, rec([one, dict(two, name='side_b.tap')]))):
        got = check_record(r)
        ck(len(got) == want, 'check_record: %d expected, %s' % (want, got))
    return bad


def main(argv):
    if argv[:1] == ['selfcheck']:
        bad = selfcheck()
        print('\n'.join(bad) or 'diskset selfcheck OK')
        return 1 if bad else 0
    if not argv:
        print(__doc__)
        return 2
    d = Disk(argv[0])
    for f in d.files():
        print('%-8s %s  sectors %d-%d' % (f[0], f[1], f[2], f[2] + f[3] - 1))
    parts = [[int(v) for v in x.split('-')] for x in argv[1:]] or [[f[2], f[3]] for f in d.files()]
    print(json.dumps({'name': '?', 'parts': parts, 'md5': d.digest(parts)}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
