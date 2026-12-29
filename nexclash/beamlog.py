"""`nexclash.py beam GAME.z80 [--rzx R | --frames N --keys K] [--nex BUILD.nex] [--at A,B] [--write LO-HI] [--read LO-HI] [--port P,P] [--ints]
[--in-frames A-B] [--rows N]` - the beam log and the reboot trap: where the picture's beam is at each event asked for.

- events    --at: an address runs; --write / --read: a byte of the range is written / read (with no event asked for: --write 0x4000-0x5AFF, the
            screen); --port: IN or OUT on a port (its low byte, or all 16 bits); --ints: interrupts taken. With --nex the
            build runs instead, booted to the snapshot's PC, and NEXTREG writes are events too (--nextreg R,R; none: 0x34-0x79, the sprites).
- rows      frame, T since the interrupt, picture line (0-191; `top` / `low` = above / below the picture) and T in the line, the PC, the event.
- summary   one line a source (kind and PC; neighbours up to 8 bytes apart, an unrolled loop, are one): how often, in how many frames, the lines from first to last, and for screen writes how many came
            before the beam showed that row (`ahead`), on it, or after (`behind`: seen a frame later). `split N`: frames in which the source
            has both, a row of a picture still old while another is new: where to look for tearing. A lead, not a verdict: two
            figures drawn by one routine, one above and one below the beam, are split and not torn.
- reboot    always on: the game reached address 0 with a ROM there. The instruction that did it, the way it came (the last jumps), the stack
            and the paging. A crash runs off into a reboot more often than it stops.
Clock: the simulator's T without the ULA's waits (nexclash.py's analysis runs); a 48K original or a build with --waits counts them, and then
the beam position is good to a few T. A recording is cut into frames as it was recorded, so its late events in a frame can lie past the last line.
Development only: no build or verifier imports it (records.py DEV_ONLY)."""
import collections

from . import floatbus
from .reboot import Reboot
from .simrun import run as play

SCREEN = (0x4000, 0x5AFF)
CAP = 200_000                 # rows kept (the summary counts them all)
KINDS = ('run', 'write', 'read', 'in', 'out', 'nextreg', 'int')


def number(s):
    return int(s, 0)


def spans(texts):
    """['0x4000-0x5AFF,0x8000'] -> [(lo, hi)]"""
    out = []
    for part in ','.join(texts or []).split(','):
        if part.strip():
            lo, _, hi = part.partition('-')
            out.append((number(lo), number(hi or lo)))
    return out


def row_of(a):
    """The picture rows a screen address shows: (first, last), or None."""
    o = a - 0x4000
    if 0 <= o < 0x1800:
        y = (o >> 5 & 0xC0) | (o >> 8 & 7) | (o >> 2 & 0x38)
        return y, y
    if 0x1800 <= o < 0x1B00:
        y = (o - 0x1800 >> 5) * 8
        return y, y + 7
    return None


class Log:
    """Events with their beam place; hooks of simrun.run, or fed by build()."""

    def __init__(self, at=(), write=(), read=(), ports=(), ints=False, nextregs=(), frames=None, model='48K'):
        self.at, self.w, self.r, self.ports, self.ints, self.nextregs = set(at), list(write), list(read), set(ports), ints, set(nextregs)
        self.frames, self.model = frames, model
        self.rows, self.n, self.frame, self.base = [], 0, 0, 0
        self.src = {}
        self.trap, self.sim = Reboot(), None
        if self.w:
            self.on_write = self._write
        if self.r:
            self.on_read = self._read

    def place(self, t):
        """(line, T in it) of the picture; line below 0 = the top border and the retrace."""
        return divmod(t - floatbus.FIRST[self.model], floatbus.LINE[self.model])

    def add(self, kind, pc, addr, value, t):
        if self.frames and not self.frames[0] <= self.frame <= self.frames[1]:
            return
        line, c = self.place(t)
        self.n += 1
        side = None
        if kind == 'write' and row_of(addr):
            a, b = row_of(addr)
            side = 'ahead' if line < a else 'behind' if line > b else 'on'
        s = self.src.setdefault((kind, pc), {'n': 0, 'lines': [], 'frames': collections.defaultdict(set), 'sides': collections.Counter()})
        s['n'] += 1
        s['frames'][self.frame].add(side)
        s['sides'][side] += 1
        s['lines'] = [min(s['lines'] + [line]), max(s['lines'] + [line])]
        if len(self.rows) < CAP:
            self.rows.append((self.frame, t, line, c, pc, kind, addr, value, side))

    # --- simrun's hooks
    def on_sim(self, sim):
        self.sim, self.base = sim, 0
        old = sim.tracer if hasattr(sim, 'tracer') else None
        if self.ports and old is None:
            keep = sim.set_tracer
            sim.set_tracer = lambda tr, *a, **k: keep(self.tap(tr), *a, **k)

    def tap(self, tr):
        log, rd, wr = self, tr.read_port, tr.write_port

        def read_port(regs, port):
            v = rd(regs, port)
            log.port('in', regs[24], port, v, log.now())
            return v

        def write_port(regs, port, value, *x):
            log.port('out', regs[24], port, value, log.now())
            return wr(regs, port, value, *x)
        tr.read_port, tr.write_port = read_port, write_port
        return tr

    def now(self):
        return self.sim.registers[25] - self.base

    def port(self, kind, pc, port, value, t):
        if port in self.ports or port & 0xFF in self.ports:
            self.add(kind, pc, port, value, t)

    def before(self, pc):
        R, mem = self.sim.registers, self.sim.memory
        if pc in self.at:
            self.add('run', pc, pc, None, self.now())
        self.trap.step(pc, R[12], floatbus._raw(getattr(mem, 'm', mem)), self.frame, getattr(mem, 'o7ffd', None))

    def _write(self, a, v, pc, mem):
        if any(lo <= a <= hi for lo, hi in self.w):
            self.add('write', pc, a, v, self.now())

    def _read(self, a, pc, mem):
        if any(lo <= a <= hi for lo, hi in self.r) and not 0 <= a - pc < 4:
            self.add('read', pc, a, None, self.now())

    def on_interrupt(self, sim, prev_pc):
        self.trap.last = None                                  # not a jump of the game's
        if self.ints:
            self.add('int', sim.registers[24], sim.registers[24], None, self.now())

    def on_frame(self, n):
        self.frame = n
        if self.replay:
            self.base = self.sim.registers[25]
    replay = False

    # --- the report
    def sources(self):
        """{(kind, first PC, last PC): the counts of its events}"""
        out, cur = {}, None
        for (kind, pc), s in sorted(self.src.items()):
            if cur is None or kind != cur[0] or pc - cur[2] > 8 or kind == 'run':
                cur = [kind, pc, pc, {'n': 0, 'lines': [], 'frames': collections.defaultdict(set), 'sides': collections.Counter()}]
            else:
                del out[tuple(cur[:3])]
                cur[2] = pc
            g = cur[3]
            g['n'] += s['n']
            g['sides'] += s['sides']
            g['lines'] = [min(g['lines'] + s['lines']), max(g['lines'] + s['lines'])]
            for f, v in s['frames'].items():
                g['frames'][f] |= v
            out[tuple(cur[:3])] = g
        return out

    def report(self, rows=40):
        out = list(self.trap.lines()) or ['Reboot    : none']
        if self.frames:
            out.append('Frames    : %d-%d logged' % self.frames)
        shown = lambda n: 'top' if n < 0 else 'low' if n > 191 else str(n)      # noqa: E731
        src = self.sources()
        out.append('Events    : %d from %d sources' % (self.n, len(src)))
        for (kind, pc, end), s in sorted(src.items(), key=lambda kv: -kv[1]['n'])[:30]:
            sides = s['sides']
            extra = ''
            if sides['ahead'] or sides['on'] or sides['behind']:
                split = sum(1 for f in s['frames'].values() if 'ahead' in f and ('behind' in f or 'on' in f))
                extra = '; ahead %d, on %d, behind %d; split %d' % (sides['ahead'], sides['on'], sides['behind'], split)
            out.append('  %-7s %s: %d in %d frames, lines %s to %s%s' % (
                kind, '%04X' % pc if pc == end else '%04X-%04X' % (pc, end), s['n'], len(s['frames']), shown(s['lines'][0]), shown(s['lines'][1]), extra))
        if len(src) > 30:
            out.append('  ... %d more sources' % (len(src) - 30))
        if rows and self.rows:
            out.append('frame      T line   +T  PC    event')
            for f, t, line, c, pc, kind, addr, value, side in self.rows[:rows]:
                out.append('%5d %6d %4s %4d  %04X  %s%s%s%s' % (
                    f, t, shown(line), c, pc, kind, '' if kind in ('run', 'int') else ' %04X' % addr,
                    '' if value is None else ' = %02X' % value, ' (%s)' % side if side else ''))
            if self.n > rows:
                out.append('... %d more (--rows N, --in-frames A-B)' % (self.n - rows))
        return '\n'.join(out)


def _build(log, z80, nex, frames, sched, waits):
    """The build run free on the Next model with pacerun's clock."""
    from . import pacerun
    snap = pacerun.snapshot_of(z80)
    sim, st = pacerun.converted_sim(nex, snap.pc, contended=waits)
    log.sim, clock, cls = sim, [0], type(sim.memory)
    log.now = lambda: clock[0]
    put, get = cls.__setitem__, cls.__getitem__
    pc = lambda: sim.registers[24]                              # noqa: E731
    if log.w:
        def setitem(s, a, v):
            log._write(a, v, pc(), s)
            put(s, a, v)
        cls.__setitem__ = setitem
    if log.r:
        def getitem(s, a):
            log._read(a, pc(), s)
            return get(s, a)
        cls.__getitem__ = getitem
    if log.ports:
        log.tap(sim.tracer)
    seen, before = [len(st['nrlog'])], [None]

    def on_pc(at, t):
        nr = st['nrlog']
        if len(nr) > seen[0]:
            for reg, v in nr[seen[0]:]:
                if reg in log.nextregs:
                    log.add('nextreg', before[0], reg, v, clock[0])
            seen[0] = len(nr)
        before[0], clock[0] = at, t
        if at in log.at:
            log.add('run', at, at, None, t)

    def on_int(at):
        clock[0] = 0
        log.on_interrupt(sim, None)

    def on_frame(f, counts):
        log.frame = f
        return False
    try:
        r = pacerun.run(sim, frames, keys=sched, st=st, phase=snap.tstates, on_frame=on_frame, on_pc=on_pc, on_int=on_int)
    finally:
        cls.__setitem__, cls.__getitem__ = put, get
    log.trap = r['trap']
    return frames


def beam(z80, rzx=None, frames=None, keys=None, stop=None, nex=None, at=(), write=(), read=(), ports=(), ints=False, nextregs=(),
         in_frames=None, rows=40, waits=False):
    """-> (report text, Log)"""
    from skoolkit.snapshot import Snapshot
    from .simrun import parse_keys
    is128 = len(Snapshot.get(z80).ram(-1)) == 0x20000
    if not (at or write or read or ports or ints or nextregs):
        write = [SCREEN]
        nextregs = range(0x34, 0x7A) if nex else ()
    log = Log(at, write, read, ports, ints, nextregs, in_frames, 'Next' if nex else '128K' if is128 else '48K')
    if nex:
        sched = [(a, b, sorted(k)) for a, b, k in parse_keys(keys or '')]
        n = _build(log, z80, nex, frames or 500, sched, waits)
        what = 'the build, free run'
    else:
        log.replay = bool(rzx)
        n = play(z80, rzx, log, frames=frames, keys=keys, stop=stop)
        what = ', '.join(rzx) if rzx else 'free run (keys: %s)' % (keys or 'none')
    return 'Source    : %s, %d frames\n%s' % (what, n, log.report(rows)), log


def add_args(p):
    p.add_argument('--nex', metavar='BUILD', help='run this build of the game instead of the original')
    p.add_argument('--waits', action='store_true', help="--nex: count the ULA's waits")
    p.add_argument('--at', action='append', help='addresses whose running is an event')
    p.add_argument('--write', action='append', help='LO-HI: writes there (default, with nothing asked for: the screen)')
    p.add_argument('--read', action='append', help='LO-HI: reads there')
    p.add_argument('--port', action='append', help='ports, e.g. 0xFE,0xFFFD')
    p.add_argument('--nextreg', action='append', help='--nex: NextRegs, e.g. 0x34-0x39 (default 0x34-0x79 with nothing asked for)')
    p.add_argument('--ints', action='store_true', help='interrupts taken')
    p.add_argument('--in-frames', help='log only frames A-B')
    p.add_argument('--rows', type=int, default=40, help='rows printed (default 40, 0 = the summary alone)')


def main(a):
    each = lambda t: [n for lo, hi in spans(t) for n in range(lo, hi + 1)]       # noqa: E731
    fr = spans([a.in_frames])[0] if a.in_frames else None
    text, log = beam(a.z80, a.rzx, a.frames, a.keys, a.stop, a.nex, each(a.at), spans(a.write), spans(a.read), each(a.port), a.ints,
                     each(a.nextreg), fr, a.rows, a.waits)
    print(text)
    return 3 if log.trap.found else 0


def selfcheck():
    """Made-up 48K programs, no game data. -> list of faults"""
    import os
    import tempfile
    from skoolkit.snapshot import write_snapshot
    bad = []
    with tempfile.TemporaryDirectory() as d:
        def go(code, **k):
            ram = [0] * 49152
            ram[0x4000:0x4000 + len(code)] = code
            p = os.path.join(d, 'x.z80')
            write_snapshot(p, ram, ['PC=32768', 'SP=61440', 'IY=23610', 'I=63'], ['iff=1', 'im=1', 'tstates=0'])
            return beam(p, frames=4, **k)[1]
        # EI: HALT: LD A,55: LD (4000),A (row 0, ahead): 1900 x DJNZ-like delay: LD (4000),A (behind): JR to HALT
        code = [0xFB, 0x76, 0x3E, 0x55, 0x32, 0x00, 0x40, 0x01, 0x00, 0x04, 0x0B, 0x78, 0xB1, 0x20, 0xFB, 0x32, 0x00, 0x40, 0x18, 0xED]
        log = go(code)
        first, late = log.src.get(('write', 0x8004)), log.src.get(('write', 0x800F))
        if not first or not late or set(first['sides']) != {'ahead'} or set(late['sides']) != {'behind'} or log.trap.found:
            bad.append('beamlog: screen writes ahead / behind the beam: %r %r, reboot %r' % (first, late, log.trap.found))
        # PUSH a chain of zeros: LD SP,9000: RET
        log = go([0x31, 0x00, 0x90, 0xC9], at=[0x8003])
        if not log.trap.found or '0x8003' not in log.trap.found[0] or 'RET' not in log.trap.found[0]:
            bad.append('beamlog: a RET to 0 not trapped: %r' % log.trap.found)
        if (('run', 0x8003) not in log.src) or log.rows[0][1] != 10:
            bad.append('beamlog: --at rows %r' % log.rows[:1])
        log = go([0xFB, 0x76, 0xD3, 0xFE, 0x18, 0xFB], ports=[0xFE], ints=True)
        if ('out', 0x8002) not in log.src or not any(k == 'int' for k, _ in log.src):
            bad.append('beamlog: port and interrupt events %r' % list(log.src))
    if row_of(0x4000) != (0, 0) or row_of(0x57FF) != (191, 191) or row_of(0x5AFF) != (184, 191) or row_of(0x5B00) is not None:
        bad.append('beamlog: screen rows')
    return bad
