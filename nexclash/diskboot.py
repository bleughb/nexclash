"""A disk game started without a disk system: its own BASIC loader runs in the simulator and the files it asks for are handed to it.
`start(disk, name)` -> a start state of the running game, or the reason there is none (nexclash/startstate.py calls it).

No disk drive, controller or disk ROM is modelled, and no system ROM is needed. Five doors are served from nexclash/disks.py's files:
- the 48 BASIC ROM's tape routine (0x0556)   LOAD / MERGE / VERIFY in BASIC ask it for a header by name, then for the data
- TR-DOS from BASIC (0x3D03)                 RANDOMIZE USR 15619: REM: LOAD / RUN / MERGE "name" [CODE [address]]
- TR-DOS from machine code (0x3D13)          read sectors, find and load a file, the small calls that go with them
- the words other systems add to LOAD         LOAD *"m";1;"name", LOAD d1"name", LOAD p5: blanked in a program as it is loaded, so that the
                                             ROM's own LOAD runs (the same length: no address moves)
- a loader's own sector code (0x3D2F)         the disk ROM's routines it goes through, on the controller of nexclash/betadisk.py
Anything else a loader does with a disk ends the run with its name: a call into the disk ROM's insides that is not known, +3DOS paged in through port 0x1FFD, a second drive, a save, a file that is not there. Copy-protected and
sector-loading disks are refused that way, never half loaded.

Where it stops: once the doors have been quiet for QUIET frames and the state classifies as RUNNING (nexclash/tape2snap.py's evidence), keys
are pressed for PROBE frames to see whether that was the game or a title in front of more loading. More loading: go on from there.
After ROUNDS of it the game loads as it is played (levels): the state is of its first part and `later` names what it asked for."""
import os
import re
import tempfile
import time
import types

from . import betadisk, diskset
from . import formats as F
from . import sk as _sk
from .disks import BASIC, CODE
from .machine import Machine, T
from skoolkit.simutils import A, B, C, D, E, H, IFF, IXh, IXl, L, PC, SP
from skoolkit.simutils import F as FLAGS

QUIET, PROBE, ROUNDS = 250, 1000, 4
MAX_FRAMES, WALL_S = 50 * 240, 150
ROM_LOAD, ROM_LOOK, ROM_NAMED = 0x0556, 0x0771, 0x07B7      # LD-BYTES; its return in the header search; after the name is printed
MAKE_ROOM, SYSVARS = 0x1655, 0x5CB6
DOORS = frozenset([ROM_LOAD]) | frozenset(range(0x3D00, 0x3E00))
AREA = {'TR-DOS': 112, 'Microdrive': 58}                    # bytes the disk system's own variables take below BASIC: programs sit above them
CH_ADD, TRSEC, TRNAME = 0x5C5D, 0x5CF4, 0x5CDD
LOAD, RUN, MERGE, VERIFY, REM, T_CODE, T_SCREEN, T_LINE = 0xEF, 0xF7, 0xD5, 0xD6, 0xEA, 0xAF, 0xAA, 0xCA
KEYS = ('ENTER', 'SPACE', '1', '0', 'S', 'K:FIRE', '5', 'Q')


class DiskStop(Exception):
    """The loader did something these doors do not serve: the reason."""


class _FrameEnd(Exception):
    pass


def _blank_snapshot(is128):
    from skoolkit.snapshot import Snapshot
    s = F.State('128K' if is128 else '48K')
    s.regs = {'pc': 0, 'sp': 0xFFFF, 'iy': 0x5C3A, 'i': 0x3F}
    s.out7ffd = 0x10
    return Snapshot.get(s.z80(), 'z80')


def plain_basic(d):
    """A BASIC program with the disk words after LOAD / MERGE / VERIFY blanked: `*"m";1;`, `d1`, `d*`, a bare `LOAD "A:"`, and `p5` as a name of one
    byte below 32 (the catalogue number). Same length. Text inside quotes and REM lines is left alone."""
    b, i = bytearray(d), 0

    def skip(j):                                # blanks, colours, a number's hidden five bytes
        while j < len(b) and (b[j] == 32 or b[j] == 14 or 16 <= b[j] <= 21):
            j += 6 if b[j] == 14 else 1 if b[j] == 32 else 2
        return j

    def quoted(j):
        while j < len(b) and b[j] == 34:
            k = b.find(b'"', j + 1)
            if k < 0:
                return len(b)
            j = k + 1
        return j

    def blank(j, k):
        for x in range(j, min(k, len(b))):
            b[x] = 32
    while i + 4 <= len(b):                      # line by line: number, length, text
        end = i + 4 + F._w(b, i + 2)
        j = i + 4
        while j < min(end, len(b)):
            c = b[j]
            if c == REM:
                break
            if c == 34:
                j = quoted(j)
                continue
            if c == 14:
                j += 6
                continue
            j += 1
            if c not in (LOAD, MERGE, VERIFY):
                continue
            k = skip(j)
            if k >= len(b):
                break
            if b[k] == 34 and b[k + 2:k + 4] == b':"':  # LOAD "A:" only names the drive
                blank(j - 1, k + 4)
            elif b[k] == 42:                      # *"m";1;name, *1;name or *"name": up to the ; before the name
                m, last = skip(k + 1), min(end, len(b))
                left, cut = 2 if b[m:m + 1] == b'"' else 1, k + 1
                while left and m < last and b[m] not in b':\r':
                    if b[m] == 59:
                        left, cut = left - 1, m + 1
                    m = quoted(m) if b[m] == 34 else m + 6 if b[m] == 14 else m + 1
                blank(k, k + 1 if left else cut)
            elif b[k] in b'dDpP' and k + 1 < len(b) and (b[k + 1] == 42 or 48 <= b[k + 1] <= 57):
                m = k + 1
                while m < len(b) and (48 <= b[m] <= 57 or b[m] == 42):
                    m += 1
                num = bytes(b[k + 1:m])
                m = skip(m)
                if b[k] in b'pP' and num.isdigit() and 0 < int(num) < 32 and m - k >= 3:
                    b[k:k + 3] = bytes([34, int(num), 34])
                    blank(k + 3, m)
                elif b[k] in b'dD':
                    blank(k, m)
        i = end
    return bytes(b)


class Doors(Machine):
    """The simulator with the four doors open onto one disk."""

    def __init__(self, disk, first, is128):
        super().__init__(_blank_snapshot(is128))
        self.disk, self.first, self.pending = disk, first, None
        self.frames, self.last_door, self.asked = 0, 0, []
        self.trdos = disk.system == 'TR-DOS'
        self.paged, self.dos_rom, self.sectors = False, False, dict(disk.sectors or {})
        self.drive = betadisk.Drive(self.sectors)

    # ---- memory and registers
    def put(self, a, data):
        m = self.sim.memory
        for i, v in enumerate(data):
            if 0x4000 <= a + i <= 0xFFFF:
                m[a + i] = v

    def word(self, a):
        m = self.sim.memory
        return m[a] | m[(a + 1) & 0xFFFF] << 8

    def poke_word(self, a, v):
        self.put(a, bytes([v & 255, v >> 8 & 255]))

    def pop(self):
        r = self.sim.registers
        v = self.word(r[SP])
        r[SP] = (r[SP] + 2) & 0xFFFF
        return v

    def used(self, f, what=''):
        self.last_door = self.frames
        text = f if isinstance(f, str) else f.shown() + what
        if text not in self.asked[-1:]:
            self.asked.append(text)
        if not isinstance(f, str) and f.sector is not None:         # where the drive stands after it: loaders read on from there
            n = f.sector + max(1, (len(f.data) + (4 if f.kind == BASIC else 0) + 255) // 256)
            self.put(TRSEC, bytes([n % 16, n // 16]))

    def find(self, name, kind):
        """The file a loader means: the name without a drive letter, no matter the case; None = the first of its kind asked for."""
        if name is None or not name.strip(b' '):
            f, self.first = self.first, None
            return f if f is not None and (kind is None or f.kind == kind) else next((x for x in self.disk.files if x.kind == kind), None)
        name = name.rstrip(b' \0')
        if len(name) == 1 and name[0] < 32 and self.disk.system == '+D':
            return self.disk.files[name[0] - 1] if name[0] <= len(self.disk.files) else None
        if name[1:2] == b':' and self.disk.system in ('TR-DOS', '+3DOS'):
            if name[:1].lower() not in b'am' and self.disk.system == '+3DOS' or name[:1].lower() not in b'a' and self.disk.system == 'TR-DOS':
                raise DiskStop('it asks for drive %s: only this one disk is here' % name[:2].decode('latin-1'))
            name = name[2:]
        want = name if self.trdos else name.lower()
        for f in self.disk.files:
            have = f.name if self.trdos else f.name.lower()
            same = have == want or self.trdos and have == want[:8].rstrip() or len(want) == 10 and have[:10] == want     # the ROM keeps 10
            if same and (kind is None or f.kind == kind):
                return f
        return None

    def need(self, name, kind):
        f = self.find(name, kind)
        if f is None:
            raise DiskStop('it asks for %s%s, which is not on the disk' % (
                'a file' if name is None else '"%s"' % name.decode('latin-1').rstrip(), {BASIC: ' (BASIC)', CODE: ' (CODE)'}.get(kind, '')))
        if not f.good:
            raise DiskStop('it loads %s, which has missing or damaged sectors' % f.shown())
        return f

    # ---- the ROM's LOAD
    def rom_load(self):
        r, m = self.sim.registers, self.sim.memory
        n, ix, ret = r[E] | r[D] << 8, r[IXl] | r[IXh] << 8, self.word(r[SP])
        if ret == ROM_LOOK and n == 17:
            want = bytes(m[ix - 17 + k] for k in range(11))
            kind = want[0] if want[0] < 4 else None
            name = None if want[1] == 0xFF else want[1:]
            f = self.pending = self.need(name, kind)
            data, p1, p2 = f.data, f.start, 0x8000
            if f.kind == BASIC:
                data, p1, p2 = plain_basic(f.data), 0x8000 if f.line is None else f.line, f.prog
            self.pending = f, data
            shown = (want[1:] if name is not None else f.name[:10].ljust(10))
            self.put(ix, bytes([want[0]]) + shown + bytes([len(data) & 255, len(data) >> 8, p1 & 255, p1 >> 8, p2 & 255, p2 >> 8]))
            r[SP] = (r[SP] + 4) & 0xFFFF        # this return address and the saved IX: go on after the name is printed (a disk prints none)
            r[PC] = ROM_NAMED
            self.last_door = self.frames
            return
        if self.pending is None:
            raise DiskStop('it calls +3DOS itself (the disk ROM paged in)' if self.dos_rom else 'it loads from tape')
        f, data = self.pending
        self.pending = None
        if r[FLAGS] & 1:
            self.put(ix, data[:n])
        self.used(f)
        r[IXl], r[IXh] = (ix + n) & 255, (ix + n) >> 8 & 255
        r[D] = r[E] = 0
        r[FLAGS] |= 1
        r[PC] = self.pop()

    # ---- TR-DOS
    def basic_command(self):
        r, m = self.sim.registers, self.sim.memory
        a, end = self.word(CH_ADD), self.word(CH_ADD) + 40
        while a < end and m[a] in (32, 58, 13, 41):
            a += 1
        if m[a] != REM:
            raise DiskStop('it enters TR-DOS itself (no command after the call)')
        rem = a
        a += 1
        while m[a] in (32, 58):
            a += 1
        cmd, cmd_at = m[a], a
        a += 1
        if cmd not in (LOAD, RUN, MERGE, VERIFY):
            raise DiskStop('its TR-DOS command is not a load (token 0x%02X)' % cmd)
        while m[a] == 32:
            a += 1
        if m[a] == 34:
            name = bytearray()
            a += 1
            while m[a] != 34 and len(name) < 20:
                name.append(m[a])
                a += 1
            a += 1
        elif chr(m[a]).isalpha() and m[a + 1] == 36:
            name = self.string(m[a])
            a += 2
        elif cmd == RUN and m[a] == 13:
            name = b'boot'
        else:
            raise DiskStop('its TR-DOS command names the file in a way not read here')
        while m[a] == 32:
            a += 1
        ret = self.pop()
        r[B] = r[C] = 0
        self.put(0x5D0F, b'\0')
        if m[a] == T_CODE or m[a] == T_SCREEN:
            f = self.need(bytes(name), CODE)
            digits, a = '', a + 1
            while m[a] in b' 0123456789' and len(digits) < 6:
                digits += chr(m[a]).strip()
                a += 1
            at = int(digits) if digits else f.start
            if cmd != VERIFY:
                self.put(at, f.data)
            self.used(f)
            if cmd == RUN:
                r[SP] = (r[SP] - 2) & 0xFFFF
                self.poke_word(r[SP], ret)
                ret = at
            r[PC] = ret
            return
        self.need(bytes(name), BASIC)
        m[rem] = 32                             # the ROM's own LOAD takes it from here, and comes back through rom_load
        if cmd == RUN:
            m[cmd_at] = LOAD
            f = self.find(bytes(name), BASIC)
            f.line = 0 if f.line is None else f.line
        r[PC] = ret

    def string(self, letter):
        """A simple string variable's value."""
        m, a = self.sim.memory, self.word(23627)
        for _ in range(2000):
            v = m[a]
            if v == 0x80:
                break
            kind = v >> 5
            if kind == 2:
                n = self.word(a + 1)
                if v & 31 == letter & 31:
                    return bytes(m[a + 3 + k] for k in range(min(n, 20)))
                a += 3 + n
            elif kind == 3:
                a += 6
            elif kind == 5:
                while not m[a + 1] & 0x80:
                    a += 1
                a += 7
            elif kind == 7:
                a += 19
            else:
                a += 3 + self.word(a + 1)
        raise DiskStop('its TR-DOS command names the file in a variable that does not exist')

    def code_call(self):
        r, m = self.sim.registers, self.sim.memory
        f, hl = r[C], r[L] | r[H] << 8
        if f == 5:
            n, count = r[D] * 16 + (r[E] & 15), r[B] or 256
            for k in range(count):
                s = self.sectors.get(n + k)
                if s is None or n + k in self.disk.damaged:
                    raise DiskStop('it reads track %d sector %d, which is %s' % (
                        (n + k) // 16, (n + k) % 16 + 1, 'damaged' if s else 'not in this file'))
                self.put((hl + 256 * k) & 0xFFFF, s)
            n += count
            self.put(TRSEC, bytes([n % 16, n // 16 & 255]))
            self.used('sectors %d-%d' % (n - count, n - 1))
        elif f in (0x0A, 0x0E):
            name, t = bytes(m[TRNAME + k] for k in range(8)).rstrip(b' \0'), m[TRNAME + 8]
            kind = {66: BASIC, 67: CODE}.get(t)
            hit = next((i for i, x in enumerate(self.disk.files) if x.name == name and (kind is None or x.kind == kind)), None)
            r[C] = 255 if hit is None else hit
            self.put(0x5D0F, bytes([r[C]]))
            if f == 0x0E:
                x = self.need(name, kind)
                self.put(hl if r[A] else x.start, x.data[:(r[E] | r[D] << 8) or None] if r[A] == 3 else x.data)
                self.used(x)
                self.put(0x5D0F, b'\0')
        elif f == 8:
            i = r[A]
            self.put(TRNAME, (self.sectors.get(i // 16) or bytes(256))[i % 16 * 16:i % 16 * 16 + 16])
        elif f == 0x13:
            self.put(TRNAME, bytes(m[(hl + k) & 0xFFFF] for k in range(16)))
        elif f == 0x14:
            self.put(hl, bytes(m[TRNAME + k] for k in range(16)))
        elif f == 1 and r[A] & 3:
            raise DiskStop('it uses drive %s: only this one disk is here' % 'ABCD'[r[A] & 3])
        elif f == 6:                                    # to this run's copy; the file on disk is never written
            n, count = r[D] * 16 + (r[E] & 15), r[B] or 256
            self.sectors.update({n + k: bytes(m[(hl + 256 * k + j) & 0xFFFF] for j in range(256)) for k in range(count)})
            self.used('sectors %d-%d written' % (n, n + count - 1))
        elif f in (9, 0x0B, 0x0C, 0x12):
            raise DiskStop('it saves to the disk')
        elif f not in (0, 1, 2, 3, 4, 7, 0x15, 0x16, 0x17, 0x18):
            raise DiskStop('it calls TR-DOS function %d' % f)
        self.last_door = self.frames
        if f not in (0x0A, 0x0E):
            r[A] = 0
        r[PC] = self.pop()

    # ---- running
    def door(self, pc):
        if pc == ROM_LOAD:
            self.rom_load()
        elif not self.trdos:
            return False
        elif pc in (0x3D13, 0x3D14):                    # each entry is a NOP and a jump: the next address does the same
            self.code_call()
        elif pc in (0x3D03, 0x3D04):
            self.basic_command()
        elif pc == 0x3D21:                              # sets its variables up and returns
            self.last_door = self.frames
            self.sim.registers[PC] = self.pop()
        elif pc in (0x3D2F, 0x3D30) and self.word(self.sim.registers[SP]) >= 0x4000:
            self.last_door = self.frames                # a bare return through the disk ROM, to the game's own code: it only pages the ROM
            self.sim.registers[PC] = self.pop()
        elif pc in (0x3D2F, 0x3D30):                    # the loader's own sector code: one routine of the disk ROM at a time
            n = len(self.drive.log)
            try:
                self.drive.rom(self.sim)
            except betadisk.DiskError as e:
                raise DiskStop('its own sector code: %s' % e)
            self.last_door = self.frames
            for how, k in self.drive.log[n:]:
                if k in self.disk.damaged:
                    raise DiskStop('it reads track %d sector %d, which is damaged' % (k // 16, k % 16 + 1))
                self.used('sectors %s by its own code' % ('written' if how == 'write' else 'read'))
        else:
            raise DiskStop('it enters the TR-DOS command line' if pc in (0x3D00, 0x3D01) else 'it calls into the disk ROM (0x%04X, for 0x%04X): its own '
                           'sector code, which these doors do not serve' % (pc, self.word(self.sim.registers[SP])))
        return True

    def write_port(self, registers, port, value, offset=0):
        if not port & 0x8002:
            if self.disk.system == '+3DOS' and port & 0xF000 == 0x1000:
                raise DiskStop('it pages the +3 disk system in (port 0x1FFD): +3DOS calls or its own sector code')
            self.paged, self.dos_rom = True, self.disk.system == '+3DOS' and not value & 0x10     # ROM 2 on a +3
        return super().write_port(registers, port, value, offset)

    def frame(self, held=frozenset()):
        """One frame at the core's full speed; run again instruction by instruction when it came to a door."""
        state, self.cov = self.save(), set()
        super().frame(held)
        if self.cov.isdisjoint(DOORS):
            self.frames += 1
            return 0, self.ins
        self.load(state)
        return self.slow_frame(held)

    def slow_frame(self, held):
        self.held, self.ins = held, []
        regs, last = self.sim.registers, [0]

        def hook(fc, pc):
            pc = regs[PC]
            while (pc == ROM_LOAD or 0x3D00 <= pc < 0x3E00) and (not self.is128 or self.out7ffd & 0x10) and self.door(pc):
                pc = regs[PC]
            if regs[T] >= self.frame_t:
                raise _FrameEnd()
            last[0] = pc
        try:
            while True:
                _sk.exec_frame(self.sim, 65535, None, hook)
        except _FrameEnd:
            pass
        self.frames += 1
        regs[T] = 0
        if regs[IFF]:
            mem = self.sim.memory
            if mem[last[0]] == 0x76 and regs[PC] == last[0]:
                regs[PC] = (regs[PC] + 1) % 65536
            self.sim.accept_interrupt(regs, mem, 0)
        return 0, self.ins

    def to_basic(self):
        """The ROM's own start, the disk system's variables, then LOAD "" typed: the first door gives the starting file."""
        for _ in range(400):
            self.frame()
            if self.word(23635) == 0x5CCB and self.view(0x50E0, 0x50E1) != b'\0':       # the copyright line is up
                break
        for _ in range(10):
            self.frame()
        r, n = self.sim.registers, AREA.get(self.disk.system)
        if n:
            keep = list(r[:30])
            r[H], r[L], r[B], r[C], r[IFF] = SYSVARS >> 8, SYSVARS & 255, 0, n, 0
            r[SP] = (r[SP] - 2) & 0xFFFF
            self.poke_word(r[SP], 0)
            r[PC] = MAKE_ROOM
            for _ in range(200000):
                self.sim.exec_frame(1, None, None)
                if r[PC] == 0:
                    break
            for k, v in enumerate(keep):
                r[k] = v
            r[SP], r[PC], r[IFF], r[28] = self.word(0x5CB2) - 1, 0x12A9, 1, 0     # the editor's loop afresh: it held pointers to what moved
            self.put(SYSVARS, bytes(n))
            self.poke_word(0x5C4F, SYSVARS + n)         # CHANS and CURCHL stood at the very start: the ROM moves only what is above it
            self.poke_word(0x5C51, SYSVARS + n)
            if self.trdos:
                self.put(0x5CC2, b'\xC9')
        for key in ('J', 'SYM+P', 'SYM+P', 'ENTER'):
            for _ in range(5):
                self.frame(frozenset(key.split('+')))
            for _ in range(5):
                self.frame()


def _state_of(m, tmp):
    """The doors' machine as a .z80, run on without the disk and judged as a tape's end is -> (state name, detail, bytes, text lines)."""
    from . import tape2snap as TS
    p = os.path.join(tmp, 'doors.z80')
    with open(p, 'wb') as f:
        f.write(m.z80_bytes())
    m2, p2 = TS.runon(p, 100, 300)
    lines = TS.read_text(m2)
    p1 = {'watch': types.SimpleNamespace(timeout=False, reason=''), 'stop': '', 'blocks_consumed': 1, 'blocks_on_tape': 1}
    st, det = TS.classify(p1, p2, lines, m2.display_view(0x4000, 0x5B00))
    with open(p, 'rb') as f:
        return st, det, f.read(), lines


def pick(disk, name=None):
    """The file to start: the one named, `boot` / `DISK` / `autoload` / `run` as the system starts it, the only BASIC program, the only
    CODE file. -> (File, how) or ([names], None) when it is a question."""
    if name:
        hit = [f for f in disk.files if f.name.decode('latin-1').lower() == name.lower() and f.kind in (BASIC, CODE)]
        if not hit:
            raise F.FormatError('no program named %s on the disk' % name)
        return sorted(hit, key=lambda f: f.kind)[0], 'named by --program'
    basic = [f for f in disk.files if f.kind == BASIC]
    auto = {'TR-DOS': b'boot', '+3DOS': b'disk', '+D': b'autoload', 'Opus': b'run', 'Microdrive': b'run'}[disk.system]
    for f in basic:
        if f.name.lower() == auto or disk.system == '+D' and f.name.lower().startswith(b'auto'):
            return f, 'the disk starts it by itself'
    if len(basic) == 1:
        return basic[0], 'the only BASIC program on the disk'
    code = [f for f in disk.files if f.kind == CODE and f.start >= 0x5B00 and len(f.data) > 1000]
    if not basic and len(code) == 1:
        return code[0], 'the only CODE file on the disk, started at its load address (nothing on the disk says so)'
    if not basic and not code:
        raise F.FormatError('no program on the disk to start (%d file(s))' % len(disk.files))
    return [f.name.decode('latin-1') for f in basic or code], None


def attempt(disk, first, is128, wall=WALL_S):
    """One machine -> dict(state, detail, data, asked, later, stop, paged)."""
    t0, m = time.time(), Doors(disk, first, is128)
    r = {'state': 'DISK_STOP', 'detail': '', 'data': None, 'asked': m.asked, 'later': [], 'stop': '', 'paged': False, 'lines': []}
    best, rounds = None, 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        try:
            if first.kind == CODE:
                m.to_basic()
                m.first = None
                m.put(first.start, first.data)
                m.used(first)
                rg = m.sim.registers
                rg[SP] = (rg[SP] - 2) & 0xFFFF
                m.poke_word(rg[SP], 0x1B76)
                rg[PC] = first.start
            else:
                m.to_basic()
            while m.frames < MAX_FRAMES and time.time() - t0 < wall:
                quiet = m.frames - m.last_door
                m.frame()
                if quiet and quiet % QUIET == 0:
                    st, det, data, lines = _state_of(m, tmp)
                    r.update(state=st, detail=det, lines=lines)
                    if st != 'RUNNING':
                        if quiet >= 4 * QUIET:
                            break
                        if quiet >= 2 * QUIET:              # a prompt of the loader's
                            for _ in range(5):
                                m.frame(frozenset(['ENTER' if quiet < 3 * QUIET else 'SPACE']))
                        continue
                    best = best or (st, det, data, len(m.asked))
                    seen, door = len(m.asked), m.last_door
                    for f in range(PROBE):
                        k = f // 20
                        m.frame(frozenset([KEYS[k // 2 % len(KEYS)]]) if k & 1 else frozenset())
                        if m.last_door != door:
                            break
                    if m.last_door == door:                 # no more loading: this was the game
                        if rounds < ROUNDS:
                            best = (st, det, data, seen)
                        break
                    rounds += 1
                    if rounds < ROUNDS:
                        best = None
                    elif rounds >= 2 * ROUNDS:
                        break
        except DiskStop as e:
            r['stop'] = str(e)
        r['paged'] = m.paged
        if best:
            r.update(state=best[0], detail=best[1], data=best[2], asked=m.asked[:best[3]], later=m.asked[best[3]:])
        elif r['stop']:
            r['state'] = 'DISK_STOP'
            r['detail'] = r['stop']
        elif r['state'] != 'DISK_STOP':
            r['data'] = _state_of(m, tmp)[2]
    return r


def start(disk, name=None, machine='auto'):
    """-> (attempt dict with `machine` and `how`, None) or (None, [names]) when the disk holds several programs."""
    first, how = pick(disk, name)
    if how is None:
        return None, first
    best = None
    for mach in {'48': ('48',), '128': ('128',)}.get(machine, ('48', '128')):
        line, first.line = first.line, first.line or 0          # RUN: a program with no autostart line starts at its first
        r = attempt(disk, first, mach == '128')
        first.line = line
        r.update(machine=mach + 'K', how=how)
        if best is None or (r['state'] == 'RUNNING' and (best['state'] != 'RUNNING' or best['paged'] or best['stop'])):
            best = r
        if best['state'] == 'RUNNING' and not best['paged'] and not best['stop']:
            break
    return best, None


# ------------------------------------------------------------------------------------------- self check (made-up disks)

def at_address(disk, spec):
    """The start state a sites table asks for (nexclash/diskset.py "start"): the disk's own loader with the keys given, to the first time the game
    runs `pc` once the last of them is down -> .z80 bytes. The same disk and spec give the same bytes. DiskStop when it does not get there.
    spec: machine 48 / 128, program (the file to start; left out: the one the disk starts), keys "FRAME:KEY/HELD ..." counted from the
    ENTER behind LOAD "", pc, frames (at most, from there)."""
    first, how = pick(disk, spec.get('program'))
    if how is None:
        raise DiskStop('the disk holds several programs: %s' % ', '.join(first))
    first.line = first.line or 0
    m, pc, keys = Doors(disk, first, spec['machine'] == '128'), int(str(spec['pc']), 0), []
    for k in str(spec.get('keys', '')).split():
        at, key, held = re.fullmatch(r'(\d+):([^/]+)/(\d+)', k).groups()
        keys.append((int(at), int(at) + int(held), key))
    m.to_basic()
    for f in range(60):                                         # the editor still sounds its key click: it would miss an ENTER
        m.frame()
    if not m.asked:
        for f in range(5):
            m.frame(frozenset(['ENTER']))
    after = max([k[0] for k in keys] or [0])
    for f in range(int(spec.get('frames', 3000)) + after):
        held = frozenset(x for a, b, k in keys if a <= f < b for x in k.split('+'))
        was = m.save(), m.frames, m.last_door, list(m.asked), dict(m.sectors)
        m.frame(held)
        if f >= after and pc in m.cov:
            m.load(was[0])
            m.frames, m.last_door, m.asked[:] = was[1], was[2], was[3]
            m.sectors.clear()
            m.sectors.update(was[4])
            m.held = held
            while m.sim.registers[PC] != pc:
                m.sim.exec_frame(1, None, None)
            return m.z80_bytes()
    raise DiskStop('the game does not come to 0x%04X in %d frames; it asked for: %s' % (pc, f + 1, ', '.join(m.asked) or 'nothing'))


def prepare(path, out_dir, known=None):
    """`python nexclash.py auto FILE.trd`: the engine that builds from this disk, by its sectors, and the start state the disk's own loader
    gives -> (path of the .z80 written, engine). ValueError with the reason otherwise."""
    from . import disks
    image = diskset.Disk(path)
    engine, want = diskset.engine_of(image, known)
    if not want.get('start'):
        raise ValueError('%s: the engine %s builds from this disk and a start state: python nexclash.py auto GAME.z80 --disk %s' % (
            os.path.basename(path), engine, os.path.basename(path)))
    with open(path, 'rb') as f:
        data = f.read()
    try:
        state = at_address(disks.read(F.identify(data, path), data), want['start'])
    except (DiskStop, F.FormatError) as e:
        raise ValueError('%s: no start state from this disk: %s' % (os.path.basename(path), e))
    os.makedirs(out_dir, exist_ok=True)
    z80 = os.path.join(out_dir, engine + '.z80')
    with open(z80, 'wb') as f:
        f.write(state)
    return z80, engine


def disk_input(a):
    """`auto FILE.trd`: the start state from the disk's own loader; `auto GAME.z80 --disk FILE.trd`: the disk beside a start state. The disk is
    known by its sectors; one that no engine builds from, or that belongs to another game than the start state, ends here with the reason."""
    try:
        if diskset.is_disk(a.z80):
            if a.disk:
                raise ValueError('give the disk as the game file or with --disk, not both')
            path, a.disk = os.path.abspath(a.z80), [a.z80]
            a.out = a.out or os.path.splitext(path)[0] + '_nexclash'
            a.z80, name = prepare(path, a.out)
            print('Disk      : %s, for the engine %s; start state made by its own loader: %s' % (os.path.basename(path), name, os.path.basename(a.z80)))
        elif a.disk:
            for p in a.disk:
                if not os.path.isfile(p):
                    raise ValueError('disk %s not found' % p)
            name, want = diskset.engine_of(diskset.Disk(a.disk[0]))
            from skoolkit.snapshot import Snapshot
            from .engines import find
            got = find(Snapshot.get(a.z80), a)
            if got is None or got.__name__.split('.')[-1] != name:
                raise ValueError('%s belongs to the engine %s, %s does not' % (os.path.basename(a.disk[0]), name, os.path.basename(a.z80)))
            print('Disk      : %s: %s' % (os.path.basename(a.disk[0]), want['name']))
        if a.disk and not a.no_nxc:
            a.no_nxc = True
            print('.nxc      : not made for a build from a disk (the format takes tapes and snapshots)')
    except (ValueError, OSError) as e:
        raise SystemExit('nexclash: %s' % e)


def _num(n):
    return b'%d' % n + b'\x0e\0\0' + n.to_bytes(2, 'little') + b'\0'


def made_basic(words, addr=0x8000, usr=0x8000):
    """10 CLEAR 32767: LOAD <words> "game"CODE: RANDOMIZE USR usr. words: what the disk system wants after LOAD; None: a TR-DOS call."""
    cmd = b'\xf9\xc0' + _num(15619) + b':\xea:\xef"game"\xaf' if words is None else b'\xef' + words + b'"game"\xaf'
    lines = [b'\xfd' + _num(32767) + b':' + cmd + b'\r', b'\xf9\xc0' + _num(usr) + b'\r']
    return b''.join((10 * k + 10).to_bytes(2, 'big') + len(t).to_bytes(2, 'little') + t for k, t in enumerate(lines))


def made_loader(name='boot'):
    p = made_basic(None)
    return name, b'B', len(p), p + b'\x80\xaa\x0a\x00'


def _entry(name, t, start, data):
    size = len(data) - 4 if t == b'B' else len(data)
    return name.encode().ljust(8) + t + start.to_bytes(2, 'little') + size.to_bytes(2, 'little') + bytes([(len(data) + 255) // 256])


def made_scl(files):
    d = b'SINCLAIR' + bytes([len(files)]) + b''.join(_entry(*f) for f in files) + b''.join(
        f[3].ljust((len(f[3]) + 255) // 256 * 256, b'\0') for f in files)
    return d + (sum(d) & 0xFFFFFFFF).to_bytes(4, 'little')


def made_hobeta(f):
    e = _entry(*f)
    h = e[:13] + bytes([0, e[13]])
    return h + (sum(b * 257 + k for k, b in enumerate(h)) & 0xFFFF).to_bytes(2, 'little') + f[3].ljust(e[13] * 256, b'\0')


def _made_dsk(prog, code):
    """A +3 disk: 40 tracks, 9 sectors of 512, two PLUS3DOS files."""
    def plus3(t, data, p1, p2):
        h = b'PLUS3DOS\x1a\x01\x00' + (128 + len(data)).to_bytes(4, 'little') + bytes([t]) + len(data).to_bytes(2, 'little') + \
            p1.to_bytes(2, 'little') + p2.to_bytes(2, 'little')
        h = h.ljust(127, b'\0')
        return h + bytes([sum(h) & 255]) + data
    img, cat, block = bytearray(b'\xe5' * (40 * 9 * 512)), bytearray(), 2
    for name, body in (('DISK       ', plus3(0, prog, 10, len(prog))), ('GAME       ', plus3(3, code, 0x8000, 0x8000))):
        n = (len(body) + 1023) // 1024
        cat += b'\0' + name.encode() + bytes([0, 0, 0, (len(body) + 127) // 128]) + bytes(range(block, block + n)).ljust(16, b'\0')
        at = (9 + 2 * block) * 512
        img[at:at + len(body)] = body
        block += n
    img[9 * 512:9 * 512 + len(cat)] = cat
    img[:512] = bytes([0, 0, 40, 9, 2, 1, 3, 2]) + bytes(504)
    d = bytearray(b'EXTENDED CPC DSK File\r\nDisk-Info\r\n'.ljust(48, b'\0') + bytes([40, 1, 0, 0]) + bytes([19] * 40)).ljust(256, b'\0')
    for t in range(40):
        info = b'Track-Info\r\n'.ljust(16, b'\0') + bytes([t, 0, 0, 0, 2, 9, 0x2A, 0xE5]) + b''.join(
            bytes([t, 0, s + 1, 2, 0, 0, 0, 2]) for s in range(9))
        d += info.ljust(256, b'\0') + img[t * 9 * 512:(t + 1) * 9 * 512]
    return bytes(d)


def _made_mgt(prog, code, state=None):
    d = bytearray(819200)
    at = 40                                             # sectors from track 4 on, by track of side 0
    items = [('auto', 1, bytes([0]) + b''.join(v.to_bytes(2, 'little') for v in (len(prog), 23755, len(prog), 10)) + prog, b''),
             ('game', 4, bytes([3]) + b''.join(v.to_bytes(2, 'little') for v in (len(code), 0x8000, 0, 0)) + code, b'')]
    if state:
        items = [('snap', 5, state[0], state[1])]
    for k, (name, t, body, regs) in enumerate(items):
        n = (len(body) + 509) // 510
        where = [(4 + (at - 40 + j) // 10, (at + j) % 10 + 1) for j in range(n)]
        e = bytes([t]) + name.encode().ljust(10) + bytes([n >> 8, n & 255, *where[0]])
        d[k * 256:k * 256 + 256] = e.ljust(220, b'\0') + regs.ljust(36, b'\0')
        for j, (c, s) in enumerate(where):
            nxt = where[j + 1] if j + 1 < n else (0, 0)
            o = (c * 20 + s - 1) * 512
            d[o:o + 512] = body[j * 510:j * 510 + 510].ljust(510, b'\0') + bytes(nxt)
        at += n
    return bytes(d)


def _made_mdr(prog, code):
    out, num = b'', 254
    for name, body in (('run', bytes([0]) + b''.join(v.to_bytes(2, 'little') for v in (len(prog), 23813, len(prog), 10)) + prog),
                       ('game', bytes([3]) + b''.join(v.to_bytes(2, 'little') for v in (len(code), 0x8000, 0xFFFF, 0xFFFF)) + code)):
        parts = [body[k:k + 512] for k in range(0, len(body), 512)]
        for k, p in enumerate(parts):
            h = bytes([1, num, 0, 0]) + b'cart'.ljust(10)
            r = bytes([4 | 2 * (k == len(parts) - 1), k]) + len(p).to_bytes(2, 'little') + name.encode().ljust(10)
            p = p.ljust(512, b'\0')
            out += h + bytes([sum(h) % 255]) + r + bytes([sum(r) % 255]) + p + bytes([sum(p) % 255])
            num -= 1
    return out + b'\0'


def _made_opd(prog, code):
    d, cat, block = bytearray(b'\xe5' * 184320), bytearray(b'\xff\0\0\0\x06\0' + b'disk'.ljust(10)), 7
    for name, body in (('run', bytes([0]) + b''.join(v.to_bytes(2, 'little') for v in (len(prog), 10, len(prog))) + prog),
                       ('game', bytes([3]) + b''.join(v.to_bytes(2, 'little') for v in (len(code), 0x8000, 0x8000)) + code)):
        end = block + (len(body) - 1) // 256
        cat += ((len(body) - 1) % 256).to_bytes(2, 'little') + block.to_bytes(2, 'little') + end.to_bytes(2, 'little') + name.encode().ljust(10)
        d[(block + 1) * 256:(block + 1) * 256 + len(body)] = body
        block = end + 1
    d[256:256 + len(cat) + 16] = cat + b'\0\0' + block.to_bytes(2, 'little') + b'\xff\xff' + b'disk'.ljust(10)
    d[:4] = b'\x18\x05\x28\x12'
    return bytes(d)


def _made_fdi(trd, bad=None):
    """The first cylinders of a TR-DOS image as an .fdi; bad: a logical sector whose CRC flag says it was not read right."""
    heads, body = bytearray(), bytearray()
    cyl = 3
    for t in range(cyl * 2):
        heads += (t * 4096).to_bytes(4, 'little') + b'\0\0' + b'\x10'
        for s in range(16):
            heads += bytes([t // 2, 0, s + 1, 1, 0 if t * 16 + s == bad else 2]) + (s * 256).to_bytes(2, 'little')
        body += trd[t * 4096:t * 4096 + 4096]
    return b'FDI\0' + b''.join(v.to_bytes(2, 'little') for v in (cyl, 2, 14 + len(heads), 14 + len(heads), 0)) + bytes(heads) + bytes(body)


def _made_udi(trd, bad=None):
    """The same as raw MFM tracks with marks and CRCs."""
    import binascii
    out = b''
    for t in range(6):
        track, marks = bytearray(), set()

        def mark(b):
            track.extend(b'\0' * 12)
            marks.update(range(len(track), len(track) + 3))
            c = binascii.crc_hqx(b'\xa1\xa1\xa1' + b, 0xFFFF)
            track.extend(b'\xa1\xa1\xa1' + b + c.to_bytes(2, 'big') + b'\x4e' * 22)
        for s in range(16):
            mark(b'\xfe' + bytes([t // 2, 0, s + 1, 1]))
            mark(b'\xfb' + trd[(t * 16 + s) * 256:][:256])
            if t * 16 + s == bad:
                track[-100] ^= 1
        bits = bytearray((len(track) + 7) // 8)
        for k in marks:
            bits[k >> 3] |= 1 << (k & 7)
        out += b'\0' + len(track).to_bytes(2, 'little') + bytes(track) + bytes(bits)
    return b'UDI!' + (16 + len(out)).to_bytes(4, 'little') + bytes([0, 2, 1, 0]) + bytes(4) + out + bytes(4)


def selfcheck():
    """Made-up disks of every kind (no game data, no system ROM): the loader on each, in its own system's words, ends as a RUNNING state with the code in
    place; a snapshot saved on a +D disk gives its registers back; a missing file, a damaged sector, the game's own sector
    code, +3DOS paging, a save and several programs are refused or asked about; a game that reads the disk when a key is pressed is
    named so; every image cut or altered anywhere is read or refused, never a crash. -> failures"""
    from skoolkit.snapshot import Snapshot
    from . import disks
    from .tape2snap import CODE as RUNS
    bad = []
    code = RUNS.ljust(700, b'\x01')
    plain, star = made_basic(b''), made_basic(b'*"m";' + _num(1) + b';')
    scl = made_scl([made_loader(), ('game', b'C', 0x8000, code)])
    sec = disks.scl(scl).sectors
    trd = b''.join(sec.get(k, bytes(256)) for k in range(6 * 16)).ljust(655360, b'\0')
    images = {'scl': scl, 'trd': trd, 'fdi': _made_fdi(trd), 'udi': _made_udi(trd), 'dsk': _made_dsk(plain, code),
              'mgt': _made_mgt(made_basic(b'd' + _num(1)), code), 'mdr': _made_mdr(star, code), 'opd': _made_opd(star, code)}
    for k, d in images.items():
        if F.identify(d) != k:
            bad.append('%s named %s' % (k, F.identify(d)))
            continue
        r, ask = start(disks.read(k, d), machine='48')
        if ask or r['state'] != 'RUNNING' or r['later'] or r['stop']:
            bad.append('%s: %s' % (k, ask or (r['state'], r['detail'], r['stop'], r['asked'])))
        elif Snapshot.get(r['data'], 'z80').ram(-1)[0x4000:0x4000 + 700] != list(code):
            bad.append('%s: the code is not in place' % k)
    r, _ = start(disks.hobeta_set([made_hobeta(made_loader()), made_hobeta(('game', b'C', 0x8000, code))]), machine='128')
    if r['state'] != 'RUNNING' or r['machine'] != '128K':
        bad.append('Hobeta set on a 128K: %s %s' % (r['state'], r['detail']))
    by_number = made_basic(b'').replace(b'"game"', b'p' + _num(2))
    if plain_basic(by_number) == by_number or b'"\x02"' not in plain_basic(by_number) or len(plain_basic(by_number)) != len(by_number):
        bad.append('LOAD p2: %r' % plain_basic(by_number))
    if plain_basic(b'\0\x0a\x08\0\xef"A:":\xfb\r') != b'\0\x0a\x08\0     :\xfb\r':
        bad.append('LOAD "A:": %r' % plain_basic(b'\0\x0a\x08\0\xef"A:":\xfb\r'))
    for words in (b'*' + _num(1) + b';', b'*"m";d;', b'*', b'*"m" ;' + _num(1) + b'; '):
        if plain_basic(made_basic(words)) != made_basic(b' ' * len(words)):
            bad.append('LOAD %r: %r' % (words, plain_basic(made_basic(words))))
    if plain_basic(made_basic(b'')) != made_basic(b''):
        bad.append('a plain LOAD was changed')
    # a saved snapshot: AF and PC on its stack
    ram = bytearray(49152)
    ram[0x4000:0x4000 + len(RUNS)] = RUNS
    ram[0xBF00 - 0x4000:0xBF06 - 0x4000] = b'\x04\x00\x34\x12\x00\x80'
    regs = struct_words(0x5C3A, 0x1111, 2, 3, 4, 5, 0xDEDE, 0xBCBC, 0x4141, 0x3F00, 0xBF00)
    st = disks.mgt(_made_mgt(b'', b'', (bytes(ram), regs))).states
    s = Snapshot.get(st[0][1].z80(), 'z80') if st else None
    if s is None or (s.pc, s.sp, s.a, s.f, s.de, s.hl, s.iy, s.im, s.iff1) != (0x8000, 0xBF06, 0x12, 0x34, 0xDEDE, 0x4141, 0x5C3A, 1, 1):
        bad.append('+D snapshot: %s' % (s and [s.pc, s.sp, s.a, s.f, s.de, s.hl, s.iy, s.im, s.iff1]))
    own = bytes.fromhex('F321532AE5C32F3D')                         # its own sector code: a disk ROM address by 0x3D2F
    p3 = bytes.fromhex('F301FD1F3E07ED7918FE')
    write = bytes.fromhex('0E0BCD133D18FE')
    # draws and polls SPACE; pressed, it reads track 1 sector 1 to 0x9000, and goes on
    later = RUNS[:10] + bytes.fromhex('FB762100403E7FDBFE1F38F5110001210090010501CD133D18E8')
    want = {'missing': (made_scl([made_loader()]), 'not on the disk'), 'own sector code': (made_scl([made_loader(), ('game', b'C', 0x8000, own)]), 'its own'),
            'write': (made_scl([made_loader(), ('game', b'C', 0x8000, write)]), 'saves'),
            'damaged .fdi': (_made_fdi(trd, 17), 'damaged'), 'damaged .udi': (_made_udi(trd, 17), 'damaged'),
            '+3DOS': (_made_dsk(plain, p3.ljust(700, b'\0')), '0x1FFD')}
    for k, (d, text) in want.items():
        r, _ = start(disks.read(F.identify(d), d), machine='48')
        if r['data'] is not None or text not in r['stop']:
            bad.append('%s: %s %s' % (k, r['state'], r['stop']))
    r, _ = start(disks.scl(made_scl([made_loader(), ('game', b'C', 0x8000, later)])), machine='48')
    if r['state'] != 'RUNNING' or not r['later'] and not any('sectors' in x for x in r['asked']):
        bad.append('levels from disk: %s %s %s %s' % (r['state'], r['asked'], r['later'], r['stop']))
    # a loader that fetches the game with its own sector code, then waits for S; the start state by a sites table's "disks" entry
    body, _w = betadisk.made_reader(0x8040)
    boot = bytes.fromhex('F32100901600' '1E00') + b'\x06\x03\xCD\x40\x80\xFB\x3E\xFD\xDB\xFE\xE6\x02\x20\xF8\xC3\x00\x90'
    files = [made_loader(), ('game', b'C', 0x8000, boot.ljust(0x40, b'\0') + body), ('part', b'C', 0x9000, code)]
    n = disks.scl(made_scl(files)).files[2].sector
    files[1] = ('game', b'C', 0x8000, (boot[:5] + bytes([n // 16, 0x1E, n % 16 + 1]) + boot[8:]).ljust(0x40, b'\0') + body)
    image, spec = made_scl(files), {'machine': '48', 'pc': '0x9000', 'keys': '100:S/9'}
    digest = diskset.Disk('made.scl', image).digest([[n, 3]])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        p = os.path.join(tmp, 'made.scl')
        with open(p, 'wb') as f:
            f.write(image)
        for what, w, text in (('right', spec, None), ('no key', dict(spec, keys='', frames=200), 'does not come to 0x9000'), ('no start', None, '--disk')):
            entry = {'name': 'made', 'parts': [[n, 3]], 'md5': digest, 'start': w}
            try:
                z = prepare(p, tmp, {'zed': [entry]})[0]
                s = Snapshot.get(z)
                if text or s.pc != 0x9000 or s.ram(-1)[0x5000:0x5000 + 700] != list(code):
                    bad.append('start state from a disk, %s: PC %04X' % (what, s.pc))
            except ValueError as e:
                if not text or text not in str(e):
                    bad.append('start state from a disk, %s: %s' % (what, e))
    _, ask = start(disks.scl(made_scl([made_loader('one'), made_loader('two')])))
    if ask != ['one', 'two']:
        bad.append('two programs: %s' % ask)
    for k, d in list(images.items()) + [('hobeta', made_hobeta(made_loader()))]:
        d = d[:70000]
        for n in list(range(0, min(len(d), 300), 7)) + list(range(300, len(d), max(1, len(d) // 40))):
            for x in (d[:n], d[:n] + bytes([d[n] ^ 0xFF]) + d[n + 1:]):
                why = F.refuses(disks.read, k, x)
                if why and why.startswith('CRASH'):
                    bad.append('%s damaged at %d: %s' % (k, n, why))
    return bad


def struct_words(*v):
    return b''.join(x.to_bytes(2, 'little') for x in v)
