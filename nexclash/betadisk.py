"""The TR-DOS disk interface as a game's own sector code meets it: the controller's ports and the disk ROM's routines it goes through.

A program in RAM cannot reach the interface's ports: they answer only while the disk ROM is paged. So a game that drives the disk itself
pushes the address of a routine INSIDE the disk ROM and jumps to 0x3D2F or the byte before it (NOP, RET there): the ROM does one OUT, one wait or one sector's
bytes and returns. `Drive` holds the controller; `Drive.rom(cpu)` does what the ROM routine on the stack does, with its registers and flags
(ROUTINES: read from the 5.03 ROM's listing, compared with it at the port level; no ROM byte is here). A routine not in ROUTINES, a second drive, a format or a sector
the image does not hold raises DiskError with a plain sentence: never a wrong answer.
Used by nexclash/diskboot.py (a disk's loader is run) and by an engine's proof: the game's own reader on a Drive beside the build's answer
from memory (`run`, nexclash/diskset.py reader).
Not modelled: time (every command is done at once), a turning disk, other sector sizes than 256 bytes. `python -m nexclash.betadisk`."""

A, F, B, C, D, E, H, L, SP, PC, IFF = 0, 1, 2, 3, 4, 5, 6, 7, 12, 24, 26
COMMAND, TRACK, SECTOR, DATA, SYSTEM = 0x1F, 0x3F, 0x5F, 0x7F, 0xFF
SIZE, A_TRACK = 256, 16
DOOR = (0x3D2E, 0x3D2F, 0x3D30)         # NOP, NOP, RET: the next address does the same
DRQ, INTRQ, NOT_FOUND, AT_ZERO = 0x40, 0x80, 0x10, 0x04


class DiskError(Exception):
    """The game's disk code did something this model does not serve: the reason."""


def and_flags(v):
    """F after AND with the result v"""
    return v & 0xA8 | (0 if v else 0x40) | 0x10 | (0 if bin(v).count('1') & 1 else 4)


class Drive:
    """The controller with one disk: sectors = {number from the disk's start: 256 bytes}; what is written goes there and is listed."""

    def __init__(self, sectors):
        self.sectors, self.log = sectors, []            # log: ('read' | 'write', sector number)
        self.track = self.sector = self.data = self.status = 0
        self.side, self.buf, self.into = 0, b'', None

    # ---- ports
    def number(self):
        if not 1 <= self.sector <= A_TRACK:
            return None
        return (self.track * 2 + self.side) * A_TRACK + self.sector - 1

    def out(self, port, v):
        port &= 0xFF
        if port == COMMAND:
            self.command(v)
        elif port == TRACK:
            self.track = v
        elif port == SECTOR:
            self.sector = v
        elif port == DATA:
            self.data = v
            if self.into is not None:
                self.buf += bytes([v])
                if len(self.buf) == SIZE:
                    self.sectors[self.into] = self.buf
                    self.log.append(('write', self.into))
                    self.into, self.buf = None, b''
        elif port == SYSTEM:
            if v & 3:
                raise DiskError('it uses drive %s: only this one disk is here' % 'ABCD'[v & 3])
            self.side = 0 if v & 0x10 else 1
        else:
            raise DiskError('it writes port 0x%02X with the disk ROM paged' % port)

    def command(self, v):
        self.buf, self.into = b'', None
        kind = v >> 4
        if kind < 2:                                    # restore, seek
            self.track = self.data if kind else 0
            self.status = 0x20 | (AT_ZERO if not self.track else 0)
        elif kind in (8, 10, 11):                       # one sector
            n = self.number()
            if n not in self.sectors:
                self.status = NOT_FOUND
                return
            self.status = 0
            if kind == 8:
                self.buf = bytes(self.sectors[n])
                self.log.append(('read', n))
            else:
                self.into = n
        elif kind == 13:
            self.status = AT_ZERO if not self.track else 0
        else:
            raise DiskError('it gives the disk controller command 0x%02X, which this model does not know' % v)

    def inp(self, port):
        port &= 0xFF
        if port == SYSTEM:
            return DRQ if self.buf or self.into is not None else INTRQ
        if port == DATA:
            if self.buf and self.into is None:
                self.data, self.buf = self.buf[0], self.buf[1:]
            return self.data
        if port in (COMMAND, TRACK, SECTOR):
            return {COMMAND: self.status, TRACK: self.track, SECTOR: self.sector}[port]
        raise DiskError('it reads port 0x%02X with the disk ROM paged' % port)

    # ---- the disk ROM's routines
    def rom(self, cpu):
        """At DOOR: the routine whose address is on the stack, done as the ROM does it; the CPU stands behind its RET.
        cpu.registers, cpu.memory: as SkoolKit's simulators have them. False: the address is RAM, a bare return (the caller's)."""
        r, m = cpu.registers, cpu.memory
        at = pop(cpu)
        if at >= 0x4000:
            r[SP] = (r[SP] - 2) & 0xFFFF
            return False
        do = ROUTINES.get(at)
        if do is None:
            r[SP] = (r[SP] - 2) & 0xFFFF
            raise DiskError('it runs the disk ROM\'s routine at 0x%04X, which this model does not know' % at)
        do(self, r, m, cpu)
        r[PC] = pop(cpu)
        return True


def pop(cpu):
    r, m = cpu.registers, cpu.memory
    v = m[r[SP]] | m[(r[SP] + 1) & 0xFFFF] << 8
    r[SP] = (r[SP] + 2) & 0xFFFF
    return v


def _put(m, a, v):
    if a >= 0x4000:
        m[a] = v


def _out(port):
    def do(d, r, m, cpu):
        d.out(r[C] if port is None else port, r[A])
    return do


def _done(r):                                           # AND 0xC0 saw the end of the command
    r[A], r[F] = INTRQ, and_flags(INTRQ)


def _wait(d, r, m, cpu):
    while d.inp(SYSTEM) & DRQ:
        if d.into is not None:
            raise DiskError('it waits for the end of a write without giving the bytes')
        d.inp(DATA)
    _done(r)
    r[IFF] = 1


def _take(d, r, m, cpu):
    """a sector's bytes to HL up"""
    if r[C] != DATA:
        raise DiskError('it reads a sector\'s bytes from port 0x%02X' % r[C])
    hl = r[H] << 8 | r[L]
    while d.inp(SYSTEM) & DRQ:
        _put(m, hl, d.inp(DATA))
        hl = (hl + 1) & 0xFFFF
        r[B] = (r[B] - 1) & 0xFF
    r[H], r[L] = hl >> 8, hl & 0xFF
    _done(r)


def _give(d, r, m, cpu):
    """a sector's bytes from HL up"""
    if r[C] != DATA:
        raise DiskError('it writes a sector\'s bytes to port 0x%02X' % r[C])
    hl = r[H] << 8 | r[L]
    while d.inp(SYSTEM) & DRQ:
        r[B] = (r[B] - 1) & 0xFF
        d.out(DATA, m[hl])
        hl = (hl + 1) & 0xFFFF
    r[H], r[L] = hl >> 8, hl & 0xFF
    _done(r)


def _move(command):
    """a head movement and its end; None: entered behind the ROM's LD A, the command is the caller's"""
    def do(d, r, m, cpu):
        d.out(COMMAND, r[A] if command is None else command)
        r[A], r[F] = 0, 0x42                            # a counted wait follows, with C as its counter; BC is kept round it
    return do


def _status(d, r, m, cpu):
    v = d.inp(COMMAND)
    r[B], r[A], r[F] = v, v & 0x7F, and_flags(v & 0x7F)
    if r[A]:
        raise DiskError('the disk ROM\'s own error branch is reached (status 0x%02X)' % v)


def _command_a(d, r, m, cpu):
    d.out(COMMAND, r[A])


def _command_read(d, r, m, cpu):
    """command 0x80 and its bytes; again up to B times; then the byte the caller's own return address points to must be 1"""
    bc = r[B], r[C]
    d.out(COMMAND, 0x80)
    _take(d, r, m, cpu)
    _read_end(d, r, m, cpu, bc)


def _read_checked(d, r, m, cpu):
    """the same routine from the status on: the caller took the bytes itself and pushed the count, then the list's address below it"""
    bc = pop(cpu)
    _read_end(d, r, m, cpu, (bc >> 8, bc & 0xFF))


def _read_end(d, r, m, cpu, bc):
    r[B], r[C] = bc
    if d.inp(COMMAND) & 0x7F:
        raise DiskError('the disk ROM\'s own error branch is reached (status 0x%02X)' % d.inp(COMMAND))
    hl = pop(cpu)
    if m[hl] != 1:
        raise DiskError('the disk ROM\'s read list goes on after a sector: not known here')
    r[H], r[L], r[A], r[F] = hl + 1 >> 8, hl + 1 & 0xFF, 1, 0x42
    r[IFF] = 1


ROUTINES = {0x2A53: _out(None), 0x2FC3: _command_a, 0x1FF3: _out(SYSTEM), 0x3EF5: _wait, 0x3FE5: _take, 0x3FCA: _give,
            0x2F55: _move(0x18), 0x2F65: _move(0x08), 0x3F33: _status, 0x2090: _command_read,
            0x2F57: _move(None), 0x2099: _read_checked}


def run(cpu, entry, drive, limit=3000000):
    """The routine at entry to its return on this Drive: cpu = a simulator whose stack pointer is set -> its registers are the result.
    Every return through DOOR into RAM is the bare RET it is."""
    r, m, ops, stop = cpu.registers, cpu.memory, cpu.opcodes, 0xFFFE
    sp = r[SP]
    r[SP] = (sp - 2) & 0xFFFF
    m[r[SP]], m[(r[SP] + 1) & 0xFFFF] = stop & 0xFF, stop >> 8
    r[PC] = entry
    for _ in range(limit):
        if r[PC] == stop and r[SP] == sp:
            return r
        if r[PC] in DOOR:
            if not drive.rom(cpu):
                r[PC] = pop(cpu)
            continue
        if r[PC] < 0x4000:
            raise DiskError('it runs ROM code at 0x%04X' % r[PC])
        ops[m[r[PC]]]()
    raise DiskError('no return after %d instructions, at 0x%04X' % (limit, r[PC]))


# a made-up reader in the shape such code has: B sectors from track D, sector E to HL; it holds no game's bytes
def made_reader(org, door=0x3D2F, inner=False):
    """-> (bytes, offset of the write entry): reads or writes B sectors from logical track D, sector E at HL. inner: the seek entered behind the
    disk ROM's LD A, with the command in A"""
    code, fix = bytearray(), []

    def rom(a):
        code.extend(b'\xDD\x21' + a.to_bytes(2, 'little') + b'\xCD\0\0')
        fix.append(len(code) - 2)

    def body(command, move):
        code.extend(b'\xC5\xE5\x3E\x3C\xCB\x42\x28\x02\xCB\xA7\x0E\xFF')        # PUSH BC, HL; side from D bit 0
        rom(0x2A53)
        code.extend(b'\x7A\xA7\x1F\x0E\x7F')                                    # the track to the data port
        rom(0x2A53)
        code.extend(b'\x3E\x18' if inner else b'')
        rom(0x2F57 if inner else 0x2F55)                                         # seek
        code.extend(b'\x7B\x0E\x5F')                                            # the sector
        rom(0x2A53)
        code.extend(b'\x3E' + bytes([command]))
        rom(0x2FC3)
        code.extend(b'\xE1\x0E\x7F')
        rom(move)
        rom(0x3EF5)
        code.extend(b'\xC1\x1C\x7B\xFE\x11\x38\x03\x1E\x01\x14')                # the next sector, the next track
        code.extend(b'\x05\xC2')
        return len(code)
    at = 0
    n = body(0x80, 0x3FE5)
    code.extend((org + at).to_bytes(2, 'little') + b'\xAF\xC9')
    at = len(code)
    m = body(0xA0, 0x3FCA)
    code.extend((org + at).to_bytes(2, 'little') + b'\xAF\xC9')
    stub = org + len(code)
    code.extend(b'\xDD\xE5\xC3' + door.to_bytes(2, 'little'))                  # PUSH IX, JP 0x3D2F
    for k in fix:
        code[k:k + 2] = stub.to_bytes(2, 'little')
    assert n < m
    return bytes(code), at


def selfcheck():
    """A made-up reader on a made-up disk: right sectors, over a side and a track; a write comes back; a sector that is not there, another
    drive, an unknown ROM routine and an unknown command are refused by name. -> failures"""
    from skoolkit.simulator import Simulator
    bad, org = [], 0x8000
    code, write = made_reader(org)
    disk = {n: bytes((n * 7 + k * 3) & 255 for k in range(SIZE)) for n in range(160)}

    def go(entry, sectors, tamper=None, own=None, **k):
        mem = [0] * 65536
        body = bytearray(own or code)
        if tamper:
            tamper(body)
        mem[org:org + len(body)] = body
        s, d = Simulator(mem), Drive(dict(sectors))
        s.registers[SP] = 0x7F00
        for q, v in k.items():
            s.registers['AFBCDEHL'.index(q)] = v
        return run(s, entry, d), s.memory, d
    r, m, d = go(org, disk, H=0x90, L=0, B=5, D=1, E=14)
    if bytes(m[0x9000:0x9500]) != b''.join(disk[k] for k in range(29, 34)) or [x[1] for x in d.log] != list(range(29, 34)) or r[A]:
        bad.append('five sectors over a track: %s' % d.log)
    r, m, d = go(org + write, disk, H=0x80, L=0, B=2, D=2, E=16)
    if d.sectors[47] != code.ljust(SIZE, b'\0')[:SIZE] or d.log != [('write', 47), ('write', 48)]:
        bad.append('two sectors written: %s' % d.log)

    for door in DOOR[:2]:
        for inner in (False, True):
            r, m, d = go(org, disk, own=made_reader(org, door, inner)[0], H=0x90, L=0, B=5, D=1, E=14)
            if bytes(m[0x9000:0x9500]) != b''.join(disk[k] for k in range(29, 34)) or r[A]:
                bad.append('through 0x%04X, seek entered %s: %s' % (door, 'inside' if inner else 'at its start', d.log))
    s, d = Simulator([0] * 65536), Drive(dict(disk))                            # the read routine's end alone: the caller took the bytes
    r, m = s.registers, s.memory
    r[SP], m[0x7F00:0x7F08] = 0x7F00, [0x99, 0x20, 0x34, 0x12, 0x00, 0x90, 0x00, 0x80]
    for want in (1, 2):
        m[0x9000], r[SP], d.status = want, 0x7F00, 0
        try:
            d.rom(s)
            if want != 1 or (r[PC], r[SP], r[B], r[C], r[A]) != (0x8000, 0x7F08, 0x12, 0x34, 1):
                bad.append('the read routine from its status on: %s' % r[:26])
        except DiskError as e:
            if want == 1:
                bad.append('the read routine from its status on: %s' % e)

    def swap(old, new):
        def do(b):
            i = b.find(old)
            b[i:i + len(new)] = new
        return do
    for what, want, k, tamper in (
            ('a sector beyond the disk', None, dict(H=0x90, L=0, B=1, D=20, E=1), None),
            ('drive B', 'drive B', dict(H=0x90, L=0, B=1, D=1, E=1), swap(b'\x3E\x3C', b'\x3E\x3D')),
            ('an unknown routine', '0x2A54', dict(H=0x90, L=0, B=1, D=1, E=1), swap(b'\x21\x53\x2A', b'\x21\x54\x2A')),
            ('a format command', '0xF0', dict(H=0x90, L=0, B=1, D=1, E=1), swap(b'\x3E\x80', b'\x3E\xF0'))):
        try:
            r, m, d = go(org, disk, tamper, **k)
            if want or d.log or any(m[0x9000:0x9100]) or not d.status & NOT_FOUND:
                bad.append('%s was served' % what)
        except DiskError as e:
            if not want or want not in str(e):
                bad.append('%s: %s' % (what, e))
    return bad


if __name__ == '__main__':
    problems = selfcheck()
    print('\n'.join(problems) or 'betadisk selfcheck OK')
    raise SystemExit(1 if problems else 0)
